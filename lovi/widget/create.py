"""Плашки «Создать виджет» и «Создать персонажа»: невысокие, главного цвета, всегда одного размера."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPen

from ..hotkey.board import blend
from ..studio import text
from ..widgets import T, reduced_motion

LIVE, CALM, AWAY = 16, 66, 500             # мс между кадрами: отзывается; ждёт мышь; никто не видит
WIDE, HIGH = 268, 72                       # размер плашки: не растёт, даже когда она в разделе одна
LEFT = Qt.AlignLeft | Qt.AlignVCenter
WORDS = {"widget": ("Создать виджет", "Опиши словами, ИИ соберёт"), "pet": ("Создать персонажа", "Опиши, ИИ нарисует")}


def soft(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


class Sketch:
    """Отклик одной плашки на мышь. where() — где она у хозяина, aimed() — под мышью ли."""

    def __init__(self, host, where, aimed):
        self.host, self.where, self.aimed = host, where, aimed
        self.hot, self.last = 0.0, time.monotonic()
        self.timer = QTimer(host)
        self.timer.timeout.connect(self.tick)

    def run(self, on):
        if on and not reduced_motion():
            self.last = time.monotonic()
            self.timer.start(CALM)
        else:
            self.timer.stop()

    def seen(self):
        """Плашка правда на экране: не прокручена, окно не свёрнуто и человек в программе."""
        host = self.host
        return (host.isVisible() and not host.window().isMinimized() and QGuiApplication.applicationState() == Qt.ApplicationActive
                and host.visibleRegion().boundingRect().intersects(self.where().toAlignedRect()))

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(.06, now - self.last), now
        if not self.seen():
            return self.pace(AWAY)
        was = self.hot
        self.step(passed, self.aimed())
        self.pace(LIVE if self.busy() else CALM)
        if self.hot != was:
            self.host.update(self.where().toAlignedRect())

    def pace(self, gap):
        if self.timer.interval() != gap:
            self.timer.setInterval(gap)

    def busy(self):
        return self.hot != float(self.aimed())

    def step(self, passed, on):
        goal = float(on)
        self.hot += (goal - self.hot) * (1 - math.exp(-passed * 9))
        if abs(goal - self.hot) < .01:
            self.hot = goal

    def wake(self):
        """Мышь пришла или ушла: отзываемся сразу, не дожидаясь тихого кадра."""
        if self.timer.isActive():
            self.pace(LIVE)

    def paint(self, p, box, kind):
        draw(p, box, kind, float(self.aimed()) if reduced_motion() else self.hot)


def draw(p, box, kind, hot):
    """Невысокая плашка: плюс в кружке слева, рядом название. hot — отклик на мышь: светлеет, а плюс проворачивается."""
    fill, ink = blend(T["ac"], "#FFFFFF", .17 * hot), QColor(T["on"])
    title, note = WORDS[kind]
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawRoundedRect(box, 22, 22)
    r, mid = 18.0, box.center().y()
    x = box.left() + 16 + 2 * r + 12
    wide = box.right() - x - 10
    faded = QColor(ink)
    faded.setAlphaF(.74)
    text(p, QRectF(x, mid - 19, wide, 20), title, 15, ink, 800, align=LEFT, elide=True)
    text(p, QRectF(x, mid + 2, wide, 17), note, 11.5, faded, 600, align=LEFT, elide=True)
    p.translate(box.left() + 16 + r, mid)
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.rotate(90 * soft(hot))
    p.setPen(QPen(fill, 2.6, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(-r * .42, 0), QPointF(r * .42, 0))
    p.drawLine(QPointF(0, -r * .42), QPointF(0, r * .42))
    p.restore()
