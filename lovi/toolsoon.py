"""Раздел «Инструменты», пока он в разработке: «Запотевшее стекло».

Карточки будущих инструментов размыты; под курсором проступают чёткие, а след
постепенно запотевает обратно. Без мыши по стеклу сам бродит огонёк.
Время кадра берётся один раз в step(), как у «Портала»."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

from .parts import font
from .typeface import DISPLAY
from .widgets import T, window_shape, WINDOW

TITLE, NOTE = "Скоро тут будет жарко", "Протри стекло и загляни, что готовится"
TOOLS = (("cutout", "Удалить фон"), ("video", "Обрезать видео"), ("audio", "Обрезать звук"),
         ("split", "Разделить PDF"), ("join", "Соединить PDF"), ("order", "Порядок страниц"))
CARD, SPACE = (236, 136), 16
LIFE, RADIUS, STRIDE, TAIL = 1.6, 112, 16, 26  # след: сколько живёт, радиус, шаг, длина
IDLE = 2.2  # секунд покоя мыши, после которых огонёк идёт сам

# значки в клетке 24×24
LINES = {
    "cutout": [[(3, 6), (3, 3), (6, 3)], [(18, 3), (21, 3), (21, 6)],
               [(3, 11), (3, 13)], [(21, 11), (21, 13)]],
    "video": [[(3, 5), (21, 5), (21, 19), (3, 19), (3, 5)],
              [(10, 9), (15, 12), (10, 15), (10, 9)]],
    "audio": [[(4, 10), (4, 14)], [(8, 6), (8, 18)], [(12, 9), (12, 15)],
              [(16, 4), (16, 20)], [(20, 10), (20, 14)]],
    "split": [[(7, 3), (17, 3), (17, 9), (7, 9), (7, 3)],
              [(7, 15), (17, 15), (17, 21), (7, 21), (7, 15)],
              [(3, 12), (6, 12)], [(10, 12), (14, 12)], [(18, 12), (21, 12)]],
    "join": [[(4, 11), (4, 4), (11, 4)], [(20, 4), (13, 4)], [(12, 7), (12, 17)],
             [(8, 15), (12, 19), (16, 15)]],
    "order": [[(18, 3), (18, 8), (13, 8)]],
}


def icon_path(kind):
    path = QPainterPath()
    for line in LINES[kind]:
        path.moveTo(*line[0])
        for point in line[1:]:
            path.lineTo(*point)
    if kind == "cutout":  # человек в рамке
        path.addEllipse(QPointF(12, 8.5), 3, 3)
        path.moveTo(6.5, 20)
        path.cubicTo(6.5, 12.5, 17.5, 12.5, 17.5, 20)
    elif kind == "order":  # стрелка по кругу
        box = QRectF(5, 5, 14, 14)
        path.arcMoveTo(box, 0)
        path.arcTo(box, 0, -315)
    return path


class ToolsSoon(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setAccessibleName("Инструменты: в разработке. " +
                               ", ".join(name for _, name in TOOLS))
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.now = self.moved = 0.0
        self.mouse = self.point = QPointF()
        self.trail = []  # (точка, когда)
        self.cache, self.layers = None, None
        self.hide()

    # --- геометрия -------------------------------------------------------
    def grid(self):
        """Где стоят карточки: между заголовком и «Каплей»."""
        scale = min(1.0, (self.width() - 64) / (3 * CARD[0] + 2 * SPACE))
        w, h = (3 * CARD[0] + 2 * SPACE) * scale, (2 * CARD[1] + SPACE) * scale
        top, bottom = 172, self.height() - 80
        return QRectF((self.width() - w) / 2, top + max(bottom - top - h, 0) / 2, w, h)

    # --- движение --------------------------------------------------------
    def showEvent(self, _):
        self.trail, self.moved = [], 0.0
        self.step()
        self.timer.start(33)

    def hideEvent(self, _):
        self.timer.stop()

    def mouseMoveEvent(self, event):
        self.mouse = event.position()
        self.moved = time.monotonic()

    def wander(self, now):
        area = self.grid()
        return area.center() + QPointF(math.sin(now * .8) * area.width() * .41,
                                       math.sin(now * 1.7) * area.height() * .36)

    def step(self):
        if self.window().isMinimized():
            return
        now = self.now = time.monotonic()
        self.point = self.wander(now) if now - self.moved > IDLE else self.mouse
        if not self.trail or math.dist(self.point.toTuple(),
                                       self.trail[-1][0].toTuple()) > STRIDE:
            self.trail.append((self.point, now))
        self.trail = [item for item in self.trail if now - item[1] < LIFE][-TAIL:]
        self.update()

    # --- карточки --------------------------------------------------------
    def card_layer(self, size, ratio, sharp):
        image = QImage(max(round(size.width() * ratio), 1), max(round(size.height() * ratio), 1),
                       QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        image.setDevicePixelRatio(ratio)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        scale = size.width() / (3 * CARD[0] + 2 * SPACE)
        p.scale(scale, scale)
        for i, (kind, name) in enumerate(TOOLS):
            box = QRectF((i % 3) * (CARD[0] + SPACE), (i // 3) * (CARD[1] + SPACE), *CARD)
            p.setPen(QPen(QColor(T["ac"]), 2) if sharp else Qt.NoPen)
            p.setBrush(QColor(T["card"] if sharp else T["soft"]))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 24, 24)
            p.save()
            p.translate(box.center().x() - 18, box.top() + 24)
            p.scale(1.5, 1.5)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac" if sharp else "fg"]), 1.8, Qt.SolidLine, Qt.RoundCap,
                          Qt.RoundJoin))
            p.drawPath(icon_path(kind))
            p.restore()
            p.setFont(font(15))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(box.left(), box.top() + 72, CARD[0], 22), Qt.AlignCenter, name)
            small = font(11)
            small.setLetterSpacing(QFont.AbsoluteSpacing, 1.5)
            p.setFont(small)
            p.setPen(QColor(T["ac"]))
            p.drawText(QRectF(box.left(), box.top() + 101, CARD[0], 18), Qt.AlignCenter, "СКОРО")
        p.end()
        return image

    def cards(self):
        """Чёткий и запотевший слои; перерисовываются при смене темы или размера."""
        size, ratio = self.grid().size(), self.devicePixelRatioF()
        key = (size.toTuple(), ratio, T["ac"], T["card"], T["fg"])
        if key != self.cache:
            sharp = self.card_layer(size, ratio, True)
            soft = self.card_layer(size, 1.0, False)
            for divisor in (4, 9):  # размытие: уменьшить и растянуть обратно
                small = soft.scaled(max(soft.width() // divisor, 1),
                                    max(soft.height() // divisor, 1),
                                    Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                soft = small.scaled(soft.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.cache, self.layers = key, (sharp, soft)
        return self.layers

    def revealed(self, sharp, area):
        """Чёткий слой, видимый только там, где протёрли."""
        image = sharp.copy()
        mask = QImage(math.ceil(area.width()), math.ceil(area.height()),
                      QImage.Format_ARGB32_Premultiplied)
        mask.fill(Qt.transparent)
        p = QPainter(mask)
        p.setPen(Qt.NoPen)
        for point, born in [(self.point, self.now), *self.trail]:
            radius = RADIUS * max(0.0, 1 - (self.now - born) / LIFE)
            if radius < 1:
                continue
            center = point - area.topLeft()
            fade = QRadialGradient(center, radius)
            fade.setColorAt(0, QColor(0, 0, 0))
            fade.setColorAt(.45, QColor(0, 0, 0))
            fade.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(fade)
            p.drawEllipse(center, radius, radius)
        p.end()
        p = QPainter(image)
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.drawImage(QRectF(0, 0, area.width(), area.height()), mask,
                    QRectF(0, 0, area.width(), area.height()))
        p.end()
        return image

    # --- рисунок ---------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        window = self.parentWidget()
        p.fillPath(window_shape(self.rect(), 0 if window.isMaximized() else WINDOW["radius"]),
                   QColor(T["bg"]))
        self.paint_title(p)
        area = self.grid()
        sharp, soft = self.cards()
        p.setOpacity(.55)
        p.drawImage(area.topLeft(), soft)
        p.setOpacity(1)
        p.drawImage(area.topLeft(), self.revealed(sharp, area))

    def paint_title(self, p):
        middle = self.width() / 2
        small = font(12)
        word = "В разработке"
        wide = QFontMetricsF(small).horizontalAdvance(word) + 42
        badge = QRectF(middle - wide / 2, 54, wide, 27)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(badge, 13.5, 13.5)
        pulse = (1 - math.cos(self.now * math.tau / 1.4)) / 2  # огонёк дышит
        dot = QColor(T["ac"])
        dot.setAlphaF(1 - .75 * pulse)
        p.setBrush(dot)
        p.drawEllipse(QPointF(badge.left() + 17, badge.center().y()),
                      4 - 1.2 * pulse, 4 - 1.2 * pulse)
        p.setFont(small)
        p.setPen(QColor(T["fg"]))
        p.drawText(badge.adjusted(29, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, word)
        head = font(27)
        head.setFamily(DISPLAY)
        head.setWeight(QFont.ExtraBold)
        p.setFont(head)
        p.drawText(QRectF(0, 92, self.width(), 40), Qt.AlignCenter, TITLE)
        p.setFont(font(14, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, 134, self.width(), 24), Qt.AlignCenter, NOTE)
