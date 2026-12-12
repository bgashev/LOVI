"""Карточка версии в «Свежести»: спокойная «Капля», а с обновлением раскрывается в «Закат»."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from .brand import NAME
from .parts import font
from .smart import halt
from .toolparts import heading
from .widgets import T, animate

WIDE, LOW, TALL = 430, 78, 176
BUTTON = {"offer": "Скачать обновление", "load": "Качаю…", "ready": "Установить и перезапустить",
          "install": "Обновляю…", "error": "Повторить обновление"}
HEADS = {"offer": "Вышло обновление", "load": "Качаю обновление", "ready": "Всё скачано",
         "install": "Перезапускаюсь", "error": "Не получилось"}


def lens_tint():
    colour = QColor(T["ac"])
    colour.setAlpha(60)
    return colour


class VersionCard(QAbstractButton):
    def __init__(self, current):
        super().__init__()
        self.current, self.version, self.stage = current, "", ""
        self.note, self.progress, self.busy = f"Сейчас стоит {current}", 0.0, False
        self.anim = None
        self.setFixedSize(WIDE, LOW)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.frames = QTimer(self)
        self.frames.timeout.connect(self.update)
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
        first = not self.stage
        self.stage, self.version, self.note = stage, version, note
        self.progress, self.busy = progress, False
        self.setEnabled(stage not in ("load", "install"))
        self.name_it()
        if first:  # карточка раскрывается из строчки в «Закат»
            halt(self.anim)
            if self.isVisible():
                self.anim = animate(self, float(self.height()), float(TALL), 520,
                                    lambda v: self.setFixedHeight(round(v)), QEasingCurve.OutBack)
            else:
                self.setFixedHeight(TALL)
        self.animate_frames()
        self.update()

    def animate_frames(self):
        if self.isVisible() and (self.stage or self.busy):
            self.frames.start(33)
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
            self.paint_sunset(p, body)
        else:
            self.paint_drop(p, body)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 1.5))
            p.drawRoundedRect(body.adjusted(2, 2, -2, -2), 24, 24)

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

    def paint_sunset(self, p, body):
        shape = QPainterPath()
        shape.addRoundedRect(body, 30, 30)
        sky = QLinearGradient(body.topLeft(), body.bottomRight())
        sky.setColorAt(0, QColor("#FF7A4D"))
        sky.setColorAt(1, QColor("#FF5231"))
        p.fillPath(shape, sky)
        p.save()
        p.setClipPath(shape)
        grow = 1 + .25 * (.5 - .5 * math.cos(time.monotonic() * math.pi / 3.5))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 28), 26 * grow))
        p.drawEllipse(QPointF(body.right() - 36, 6), 72 * grow, 72 * grow)
        p.restore()
        white = QColor("#FFFFFF")
        p.setPen(white)
        p.setFont(font(15))
        p.drawText(QPointF(22, 33), HEADS[self.stage])
        if self.stage == "offer":
            chip = QRectF(body.right() - 82, 17, 62, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(white)
            p.drawRoundedRect(chip, 12, 12)
            p.setPen(QColor("#E8431F"))
            p.setFont(font(11))
            p.drawText(chip, Qt.AlignCenter, "новое")
        x = 22.0
        for text, face, alpha in ((self.current, heading(17), 140), ("→", font(18, False), 180),
                                  (self.version, heading(32), 255)):
            p.setFont(face)
            p.setPen(QColor(255, 255, 255, alpha))
            shift = 3 * math.sin(time.monotonic() * 4.5) if text == "→" else 0
            p.drawText(QPointF(x + shift, 82), text)
            x += QFontMetricsF(face).horizontalAdvance(text) + 13
        if self.note:
            p.setFont(font(11, False))
            p.setPen(QColor(255, 255, 255, 215))
            room = QRectF(22, 91, body.width() - 40, 18)
            p.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, QFontMetricsF(p.font()).elidedText(
                self.note, Qt.ElideRight, room.width()))
        pill = QRectF(20, body.bottom() - 62 + (0 if not self.underMouse() else -2),
                      body.width() - 38, 46)
        round_ = QPainterPath()
        round_.addRoundedRect(pill, 23, 23)
        p.fillPath(round_, white)
        if self.stage == "load":
            p.save()
            p.setClipPath(round_)
            p.fillRect(QRectF(pill.left(), pill.top(), pill.width() * self.progress,
                              pill.height()), lens_tint())
            p.restore()
        p.setPen(QColor("#E8431F"))
        p.setFont(font(14))
        label = BUTTON[self.stage]
        if self.stage == "load":
            label = f"Качаю… {self.progress * 100:.0f}%"
        p.drawText(pill, Qt.AlignCenter, label)
