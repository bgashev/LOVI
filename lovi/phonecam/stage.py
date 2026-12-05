"""Крупный телефон с QR-кодом и полоса этапов подключения с картинками."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..touchpad.page import Phone
from ..toolparts import painter
from ..widgets import T

RATIO = .487            # ширина к высоте, как у нынешних телефонов
STEPS = (("qr", "Наведи камеру"), ("tap", "Нажми «Начать»"), ("pc", "Разреши здесь"),
         ("live", "В эфире"))
CURRENT = {"off": -1, "wait": 0, "ask": 2, "on": 3}


def tinted(name, alpha):
    colour = QColor(T[name])
    colour.setAlpha(alpha)
    return colour


def line_pen(colour, wide):
    return QPen(QColor(colour), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def sketch(p, kind, c, size, colour):
    """Картинка этапа в квадрате size с центром c (рисуется в сетке 40×40)."""
    p.save()
    p.translate(c.x() - size / 2, c.y() - size / 2)
    p.scale(size / 40, size / 40)
    p.setPen(line_pen(colour, 2.4))
    p.setBrush(Qt.NoBrush)
    if kind == "qr":                    # телефон смотрит на код
        for x, y in ((7, 7), (23, 7), (7, 23)):
            p.drawRoundedRect(QRectF(x, y, 10, 10), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        for x, y in ((23, 23), (29, 29), (29, 23), (23, 29)):
            p.drawRect(QRectF(x, y, 4, 4))
    elif kind == "tap":                 # палец жмёт кнопку на телефоне
        p.drawRoundedRect(QRectF(10, 4, 20, 32), 5, 5)
        p.drawRoundedRect(QRectF(14, 20, 12, 7), 3.5, 3.5)
        p.drawArc(QRectF(15, 9, 10, 10), 20 * 16, 140 * 16)
    elif kind == "pc":                  # компьютер с галочкой
        p.drawRoundedRect(QRectF(5, 7, 30, 21), 3, 3)
        p.drawLine(QPointF(14, 34), QPointF(26, 34))
        p.drawLine(QPointF(20, 28), QPointF(20, 34))
        p.drawPolyline([QPointF(14, 18), QPointF(18.5, 22), QPointF(26, 14)])
    elif kind == "live":                # камера и волны
        p.drawRoundedRect(QRectF(5, 12, 21, 17), 4, 4)
        p.drawPolyline([QPointF(26, 18), QPointF(35, 13), QPointF(35, 28), QPointF(26, 23)])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawEllipse(QPointF(11.5, 18), 2.6, 2.6)
    p.restore()


class Steps(QWidget):
    """Четыре этапа в ряд: пройденные с галочкой, текущий горит и «дышит»."""

    def __init__(self):
        super().__init__()
        self.now, self.clock = -1, 0.0
        self.setFixedHeight(84)
        self.setAccessibleName("Этапы подключения")
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.tick)

    def show_mode(self, mode):
        self.now = CURRENT.get(mode, -1)
        moving = mode in ("wait", "ask") and self.isVisible()
        if moving and not self.timer.isActive():
            self.timer.start()
        elif not moving:
            self.timer.stop()
        self.update()

    def showEvent(self, _):
        if self.now in (0, 2):
            self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def tick(self):
        self.clock = (self.clock + .02) % 1
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        count = len(STEPS)
        wide = min(150.0, self.width() / count)
        left = (self.width() - wide * count) / 2
        for i, (kind, name) in enumerate(STEPS):
            c = QPointF(left + wide * (i + .5), 30)
            done, now = i < self.now, i == self.now
            if i:       # перемычка от прошлого этапа
                p.setPen(line_pen(T["ac" if i <= self.now else "line"], 3))
                p.drawLine(QPointF(c.x() - wide + 32, 30), QPointF(c.x() - 32, 30))
            p.setPen(Qt.NoPen)
            if now:
                p.setBrush(tinted("ac", int(70 * (1 - self.clock))))
                p.drawEllipse(c, 24 + 6 * self.clock, 24 + 6 * self.clock)
            p.setBrush(QColor(T["ac"]) if now else tinted("ac", 36) if done else QColor(T["soft"]))
            p.drawEllipse(c, 24, 24)
            sketch(p, kind, c, 30, T["on"] if now else T["ac"] if done else T["mu"])
            if done:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ok"]))
                badge = c + QPointF(18, 15)
                p.drawEllipse(badge, 8, 8)
                p.setPen(line_pen("#FFFFFF", 2))
                p.drawPolyline([badge + QPointF(-3.5, 0), badge + QPointF(-1, 2.5),
                                badge + QPointF(3.5, -2.5)])
            p.setFont(font(10))
            p.setPen(QColor(T["fg" if now else "mu"]))
            p.drawText(QRectF(c.x() - wide / 2, 62, wide, 18), Qt.AlignCenter,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, int(wide)))


class BigPhone(Phone):
    """Телефон во всю высоту панели; пропорции постоянные, код растёт вместе с ним."""

    def __init__(self, code):
        super().__init__(code)
        self.setMinimumSize(220, 180)

    def body(self):
        high = max(170.0, min(820.0, self.height() - 16.0, (self.width() - 90) / RATIO))
        wide = high * RATIO
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def resizeEvent(self, _):
        body = self.body()
        side = int(max(124, min(300, body.width() - 30, body.height() - 30)))
        self.code.setFixedSize(side, side)
        c = body.center()
        self.code.move(round(c.x() - side / 2), round(c.y() - side / 2))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = self.body()
        corner = body.width() * .17
        c = body.center()
        if self.mode in ("wait", "ask"):
            p.setBrush(Qt.NoBrush)
            for k in range(3):
                share = (self.clock + k / 3) % 1
                p.setPen(QPen(tinted("ac", int(100 * (1 - share))), 1.5))
                grow = share * 40
                p.drawRoundedRect(body.adjusted(-grow, -grow * .3, grow, grow * .3),
                                  corner + grow, corner + grow)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        for x, y, h in ((-4, .2, .07), (-4, .29, .07), (body.width() + 1, .25, .12)):  # кнопки
            p.drawRoundedRect(QRectF(body.left() + x, body.top() + body.height() * y, 3,
                                     body.height() * h), 1.5, 1.5)
        p.setPen(QPen(QColor(T["fg"]), 6))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(body, corner, corner)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        island = body.width() * .3
        p.drawRoundedRect(QRectF(c.x() - island / 2, body.top() + 13, island, island * .27),
                          island * .135, island * .135)
        p.drawRoundedRect(QRectF(c.x() - island * .6, body.bottom() - 15, island * 1.2, 4), 2, 2)
        if self.mode == "wait" and self.code.matrix:
            self.corners(p)
        elif self.mode == "ask":
            self.ask(p, c, body)
        elif self.mode == "on":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(c, 52, 52)
            p.setPen(line_pen("#FFFFFF", 8))
            p.drawPolyline([c + QPointF(-23, 1), c + QPointF(-7, 17), c + QPointF(24, -15)])
        elif self.mode == "off":
            p.setPen(line_pen(T["mu"], 6))
            p.drawArc(QRectF(c.x() - 32, c.y() - 32, 64, 64), 125 * 16, 290 * 16)
            p.drawLine(c + QPointF(0, -43), c + QPointF(0, -13))
        p.end()

    def corners(self, p):
        """Уголки видоискателя вокруг кода: сам код не перекрываем."""
        gap = 5 + 3 * abs(self.clock * 6 % 2 - 1)
        box = QRectF(self.code.geometry()).adjusted(-gap, -gap, gap, gap)
        p.setPen(line_pen(T["ac"], 3.5))
        p.setBrush(Qt.NoBrush)
        for point, dx, dy in ((box.topLeft(), 1, 1), (box.topRight(), -1, 1),
                              (box.bottomLeft(), 1, -1), (box.bottomRight(), -1, -1)):
            p.drawPolyline([point + QPointF(0, 20 * dy), point, point + QPointF(20 * dx, 0)])

    def ask(self, p, c, body):
        """Телефон постучался: ждём нажатия на компьютере."""
        pulse = abs(self.clock * 8 % 2 - 1)
        p.setPen(Qt.NoPen)
        p.setBrush(tinted("ac", 40))
        p.drawEllipse(c + QPointF(0, -24), 54 + 6 * pulse, 54 + 6 * pulse)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(c + QPointF(0, -24), 46, 46)
        sketch(p, "pc", c + QPointF(0, -24), 56, T["on"])
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11))
        p.drawText(QRectF(body.left() + 10, c.y() + 44, body.width() - 20, 60),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, "Нажми «Разрешить» на компьютере")
