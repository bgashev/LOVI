"""«Рой в шапке»: пока идёт созвон, а человек в другом разделе, Рой уменьшается, перелетает
наверх и остаётся живым; наведи, чтобы появились микрофон и «Закончить», нажми, чтобы вернуться."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T
from . import lens, orbs
from .swarm import Cloud

RADIUS = 15.0
TOP = 62          # под верхней панелью окна
WIDTH, HIGH = 300, 56


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


class MiniCall(QWidget):
    def __init__(self, call):
        super().__init__(call.page.window())
        self.call = call
        self.setMouseTracking(True)
        self.cloud = Cloud(70)
        self.flight = 0.0       # 0 — рой в центре созвона, 1 — на месте в шапке
        self.fan = 0.0          # раскрытие спутников
        self.hover = False
        self.near = ""
        self.start = (QPointF(), 40.0)
        self.trail = []
        self.leaving = False
        self.fade = 0.0
        self.move = QVariantAnimation(self)
        self.move.setDuration(780)
        self.move.setEasingCurve(QEasingCurve.InOutCubic)
        self.move.setStartValue(0.0)
        self.move.setEndValue(1.0)
        self.move.valueChanged.connect(self.fly)
        self.move.finished.connect(self.land)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- появление и уход --------------------------------------------------------------
    def spot(self):
        return QPointF(self.window().width() / 2, TOP + HIGH / 2 - 4)

    def appear(self):
        call, window = self.call, self.window()
        ball = call.ball or call.room()
        self.start = (QPointF(call.mapTo(window, call.centre().toPoint())), ball[1] * .92)
        self.leaving, self.flight, self.trail = False, 0.0, []
        self.setGeometry(window.rect())          # на время полёта — во всё окно
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.show()
        self.raise_()
        self.clock.start()
        self.move.start()

    def leave(self):
        self.leaving = True
        self.move.stop()

    def fly(self, share):
        self.flight = share
        if self.leaving:
            return
        self.trail.append((self.centre(), time.monotonic()))

    def land(self):
        if self.leaving:
            return
        self.flight = 1.0
        spot = self.spot()
        self.setGeometry(int(spot.x() - WIDTH / 2), TOP, WIDTH, HIGH)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.raise_()

    def centre(self):
        spot = self.spot()
        if self.width() < self.window().width() - 4:     # уже в шапке
            return QPointF(WIDTH / 2, HIGH / 2 - 4)
        start = self.start[0]
        k = self.flight
        control = QPointF(spot.x() + 220, start.y() * .35)  # дуга: рой уходит вбок и вверх
        x = (1 - k) ** 2 * start.x() + 2 * (1 - k) * k * control.x() + k * k * spot.x()
        y = (1 - k) ** 2 * start.y() + 2 * (1 - k) * k * control.y() + k * k * spot.y()
        return QPointF(x, y)

    def radius(self):
        k = QEasingCurve(QEasingCurve.InOutCubic).valueForProgress(min(1.0, self.flight))
        return self.start[1] + (RADIUS - self.start[1]) * k

    # --- события -----------------------------------------------------------------------
    def tick(self):
        if not self.call.clock.isActive():
            self.clock.stop()
            self.hide()
            return
        self.fan += ((1.0 if self.hover else 0.0) - self.fan) * .2
        self.fade += ((0.0 if self.leaving else 1.0) - self.fade) * .2
        if self.leaving and self.fade < .03:
            self.clock.stop()
            self.hide()
            return
        self.cloud.advance("think" if self.call.phase in ("think", "closing") else
                           "hear" if self.call.phase == "listen" else "idle")
        now = time.monotonic()
        self.trail = [t for t in self.trail if now - t[1] < .5]
        self.update()

    def enterEvent(self, event):
        self.hover = True

    def leaveEvent(self, event):
        self.hover, self.near = False, ""

    def targets(self):
        c = self.centre()
        return {"mute": QPointF(c.x() - 50 * self.fan, c.y() + 2),
                "end": QPointF(c.x() + 100 * self.fan, c.y() + 2)}

    def mouseMoveEvent(self, event):
        self.near = self.hit(event.position())

    def hit(self, point):
        if self.fan > .5:
            for name, where in self.targets().items():
                if (point - where).manhattanLength() < 22:
                    return name
        return "orb" if (point - self.centre()).manhattanLength() < 24 else ""

    def mousePressEvent(self, event):
        name = self.hit(event.position())
        if name == "mute":
            self.call.toggle_mute()
        elif name == "end":
            self.call.finish()
        elif name == "orb":
            self.window().switch_to("chat")

    # --- рисунок -----------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(min(1.0, self.fade + .0001))
        call, now = self.call, time.monotonic()
        centre, radius = self.centre(), self.radius()
        tone = QColor(T["ac"])
        for point, born in self.trail:        # хвост полёта
            age = (now - born) / .5
            tone.setAlphaF(max(0.0, .5 * (1 - age)))
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            size = max(1.0, radius * .22 * (1 - age))
            p.drawEllipse(point, size, size)
        settled = self.width() < self.window().width() - 4
        if settled:
            self.paint_pill(p, centre)
        loud = call.shown
        halo = QRadialGradient(centre, radius * 2.2)
        near, far = QColor(T["ac"]), QColor(T["ac"])
        near.setAlphaF(.10 + .28 * loud)
        far.setAlphaF(0)
        halo.setColorAt(0, near)
        halo.setColorAt(1, far)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(centre, radius * 2.2, radius * 2.2)
        kind = call.page.persona.orb()
        thinking = call.phase in ("think", "closing")
        if kind in orbs.DRAW:
            orbs.paint(kind, p, centre, radius * .92, now, call.spin, call.pondering,
                       0.0 if thinking else call.shown)
        else:
            self.cloud.paint(p, centre, radius * .92, max(.45, radius / 60))
        if settled:
            self.paint_extras(p, centre)
        p.end()

    def paint_pill(self, p, centre):
        card, line = QColor(T["card"]), QColor(T["line"])
        left, right = centre.x() - 24 - 42 * self.fan, centre.x() + 24 + 98 * self.fan
        body = QRectF(left, centre.y() - 21, right - left, 42)
        card.setAlphaF(.0 + .93 * min(1.0, .35 + self.fan))
        line.setAlphaF(.7 * min(1.0, self.fan * 1.4))
        p.setBrush(card)
        p.setPen(QPen(line, 1))
        if self.fan > .02:
            p.drawRoundedRect(body, 21, 21)

    def paint_extras(self, p, centre):
        call = self.call
        seconds = int(time.monotonic() - getattr(call, "since", time.monotonic()))
        p.setFont(font(13, True))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(centre.x() + 24, centre.y() - 12, 60, 24),
                   Qt.AlignVCenter, f"{seconds // 60}:{seconds % 60:02d}")
        if self.fan < .03:
            return
        for name, where in self.targets().items():
            hot = self.near == name
            p.setOpacity(self.fan * self.fade)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if name == "end" else mix(T["soft"], T["fg"], .12 if hot else 0))
            p.drawEllipse(where, 15, 15)
            ink = QColor("#ffffff" if name == "end" else T["fg"])
            lens.draw(p, "close" if name == "end" else "mic", where, 15, ink, 1.8)
            if name == "mute" and call.muted:
                p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(where + QPointF(-7, 7), where + QPointF(7, -7))
        p.setOpacity(self.fade)
