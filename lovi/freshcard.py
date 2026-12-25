"""Карточка версии в «Свежести»: спокойная «Капля», а с обновлением становится «Капсулой»."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from .brand import NAME
from .parts import font
from .toolparts import heading
from .widgets import T

WIDE, LOW = 430, 78
BUTTON = {"offer": "Скачать обновление", "load": "Качаю…", "ready": "Установить и перезапустить",
          "install": "Обновляю…", "error": "Повторить обновление"}
HEADS = {"offer": "Вышла", "load": "Качаю обновление", "ready": "Всё скачано",
         "install": "Перезапускаюсь", "error": "Не получилось"}


class VersionCard(QAbstractButton):
    def __init__(self, current):
        super().__init__()
        self.current, self.version, self.stage = current, "", ""
        self.note, self.progress, self.busy = f"Сейчас стоит {current}", 0.0, False
        self.shown = 0.0  # заливка догоняет загрузку плавно
        self.setFixedSize(WIDE, LOW)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.frames = QTimer(self)
        self.frames.timeout.connect(self.tick)
        self.name_it()

    def name_it(self):
        text = (f"{HEADS[self.stage]}: {self.version}. {BUTTON[self.stage]}. {self.note}"
                if self.stage else f"Проверить версию {NAME}. {self.note}")
        self.setAccessibleName(text)
        self.setText(BUTTON[self.stage] if self.stage else f"Проверить версию {NAME}")

    def say(self, note, busy=False):
        """Спокойное состояние: что ответила проверка."""
        self.note, self.busy = note, busy
        if not self.stage:
            self.name_it()
        self.animate_frames()
        self.update()

    def offer(self, stage, version, note="", progress=0.0):
        if stage == "load" and self.stage != "load":
            self.shown = 0.0
        self.stage, self.version, self.note = stage, version, note
        self.progress, self.busy = progress, False
        self.setEnabled(stage not in ("load", "install"))
        self.name_it()
        self.animate_frames()
        self.update()

    def tick(self):
        self.shown += (self.progress - self.shown) * .0917
        self.update()

    def animate_frames(self):
        if self.isVisible() and (self.stage or self.busy):
            self.frames.start(16)
        else:
            self.frames.stop()

    def showEvent(self, _):
        self.animate_frames()

    def hideEvent(self, _):
        self.frames.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.stage:
            self.paint_capsule(p, body)
        else:
            self.paint_drop(p, body)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 1.5))
            radius = 36 if self.stage else 24
            p.drawRoundedRect(body.adjusted(2, 2, -2, -2), radius, radius)

    def paint_drop(self, p, body):
        p.setPen(QPen(QColor(T["ac"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(body, 26, 26)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QPointF(22, 34), f"Проверить версию {NAME}")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(22, 56), QFontMetricsF(p.font()).elidedText(
            self.note, Qt.ElideRight, body.width() - 104))
        drop = QRectF(body.right() - 64, 15, 48, 48)
        p.setPen(Qt.NoPen)
        if self.underMouse():  # вокруг кнопки загорается мягкое кольцо
            halo = QColor(T["ac"])
            halo.setAlpha(60)
            p.setBrush(halo)
            p.drawEllipse(drop.adjusted(-5, -5, 5, 5))
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(drop)
        p.save()
        p.translate(drop.center())
        if self.busy:
            p.rotate(time.monotonic() * 440 % 360)
        elif self.underMouse():
            p.rotate(60)
        p.setPen(QPen(QColor(T["on"]), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        round_ = QRectF(-9, -9, 18, 18)
        arrow = QPainterPath()
        arrow.arcMoveTo(round_, 0)
        arrow.arcTo(round_, 0, -315)
        arrow.lineTo(9, -4)
        p.drawPath(arrow)
        p.drawPolyline([QPointF(9, -9), QPointF(9, -4), QPointF(4, -4)])
        p.restore()

    def paint_capsule(self, p, body):
        """Тонкая капсула: свет заливает её слева направо."""
        accent, radius = QColor(T["ac"]), body.height() / 2
        shape = QPainterPath()
        shape.addRoundedRect(body, radius, radius)
        p.fillPath(shape, QColor(T["card"]))
        share = {"offer": 0.0, "ready": 1.0, "install": 1.0}.get(self.stage, self.shown)
        if share > 0:
            edge = body.left() + body.width() * min(1.0, share)
            light = QLinearGradient(body.left(), 0, edge, 0)
            for at, alpha in ((0, 0), (1, 105)):
                tint = QColor(accent)
                tint.setAlpha(alpha)
                light.setColorAt(at, tint)
            p.save()
            p.setClipPath(shape)
            p.fillRect(QRectF(body.left(), body.top(), edge - body.left(), body.height()), light)
            if share < .999 and self.stage == "load":  # светящаяся кромка
                for width, alpha in ((14, 22), (8, 45), (2, 255)):
                    glow = QColor(accent)
                    glow.setAlpha(alpha)
                    p.fillRect(QRectF(edge - width / 2, body.top(), width, body.height()), glow)
            p.restore()
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body, radius, radius)

        dot = QRectF(body.left() + 10, body.center().y() - 27, 54, 54)
        p.setPen(Qt.NoPen)
        if self.underMouse() and self.isEnabled():
            halo = QColor(accent)
            halo.setAlpha(60)
            p.setBrush(halo)
            p.drawEllipse(dot.adjusted(-5, -5, 5, 5))
        p.setBrush(accent)
        p.drawEllipse(dot)
        self.paint_sign(p, dot.center())

        room = body.right() - 22
        if self.stage == "load":
            face, value = heading(28), f"{self.progress * 100:.0f}%"
            wide = QFontMetricsF(face).horizontalAdvance(value)
            p.setFont(face)
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(room - wide, body.top(), wide + 2, body.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, value)
            room -= wide + 14
        left = dot.right() + 14
        head = f"{HEADS[self.stage]} {self.version}" if self.stage == "offer" else HEADS[self.stage]
        note = self.note
        if self.stage == "offer":
            note = "Нажми, чтобы скачать"
        elif self.stage == "load":
            note = " · ".join(filter(None, (self.version, self.note)))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QPointF(left, 34), head)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QPointF(left, 55), QFontMetricsF(p.font()).elidedText(
            note, Qt.ElideRight, room - left))

    def paint_sign(self, p, centre):
        """Значок в круге: стрелка, галочка, вращение или повтор."""
        now = time.monotonic()
        p.save()
        p.translate(centre)
        p.setPen(QPen(QColor("#FFFFFF"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.stage in ("offer", "load"):
            if self.stage == "load":  # стрелка падает снова и снова
                step = now % 1.1 / 1.1
                p.translate(0, -6 + 11 * step * step)
                p.setOpacity(min(1.0, step / .35, (1 - step) / .3))
            p.drawLine(QPointF(0, -8), QPointF(0, 7))
            p.drawPolyline([QPointF(-6, 1), QPointF(0, 7), QPointF(6, 1)])
        elif self.stage == "ready":
            p.drawPolyline([QPointF(-8, 0), QPointF(-3, 5), QPointF(8, -6)])
        else:
            if self.stage == "install":
                p.rotate(now * 360 % 360)
            round_ = QRectF(-9, -9, 18, 18)
            arc = QPainterPath()
            arc.arcMoveTo(round_, 0)
            arc.arcTo(round_, 0, -300)
            p.drawPath(arc)
            if self.stage == "error":
                p.drawPolyline([QPointF(9, -8), QPointF(9, -2), QPointF(3, -2)])
        p.restore()
