"""Карточка версии в «Свежести»: крупный номер слева, справа круглая кнопка с кольцом хода."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton

from .brand import NAME
from .parts import font
from .toolparts import heading
from .widgets import T, reduced_motion

WIDE, LOW = 430, 116
BUTTON = {"offer": "Скачать обновление", "load": "Качаю…", "ready": "Установить и перезапустить",
          "install": "Обновляю…", "error": "Повторить обновление"}
HEADS = {"offer": "Вышла", "load": "Качаю обновление", "ready": "Всё скачано",
         "install": "Перезапускаюсь", "error": "Не получилось"}
ROLL, PROUD = .9, 2.4       # сколько крутятся цифры и сколько держится зелёная галочка


def out(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 4


class VersionCard(QAbstractButton):
    def __init__(self, current):
        super().__init__()
        self.current, self.version, self.stage = current, "", ""
        self.note, self.progress, self.busy = f"Сейчас стоит {current}", 0.0, False
        self.shown = 0.0            # кольцо догоняет загрузку плавно
        self.number, self.was = current, current
        self.rolled = self.proud = -10.0
        self.light = QPointF(WIDE - 50, 36)
        self.setFixedSize(WIDE, LOW)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setMouseTracking(True)
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.tick)
        self.name_it()

    def name_it(self):
        text = (f"{HEADS[self.stage]}: {self.version}. {BUTTON[self.stage]}. {self.note}"
                if self.stage else f"Проверить версию {NAME}. {self.note}")
        self.setAccessibleName(text)
        self.setText(BUTTON[self.stage] if self.stage else f"Проверить версию {NAME}")

    def say(self, note, busy=False):
        """Спокойное состояние: что ответила проверка."""
        if self.busy and not busy and note.endswith("самая свежая"):
            self.proud = time.monotonic()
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
        self.roll(version or self.current)
        self.setEnabled(stage not in ("load", "install"))
        self.name_it()
        self.animate_frames()
        self.update()

    def roll(self, number):
        if number != self.number:
            self.was, self.number, self.rolled = self.number, number, time.monotonic()

    def moving(self):
        now = time.monotonic()
        if self.busy or self.stage in ("load", "install"):
            return True
        if reduced_motion():
            return False
        return self.stage == "offer" or now - self.rolled < ROLL + .4 or now - self.proud < PROUD

    def tick(self):
        self.shown += (self.progress - self.shown) * .0917
        self.update()
        if not self.moving():
            self.frames.stop()

    def animate_frames(self):
        if self.isVisible() and self.moving():
            self.frames.start(16)
        else:
            self.frames.stop()

    def showEvent(self, _):
        self.animate_frames()

    def hideEvent(self, _):
        self.frames.stop()

    def mouseMoveEvent(self, event):
        self.light = event.position()
        self.update()
        super().mouseMoveEvent(event)

    def words(self):
        """Строка под номером."""
        if self.stage == "offer":
            return f"Вышла новая · у тебя {self.current}. Нажми, чтобы скачать"
        if self.stage == "load":
            return " · ".join(filter(None, (f"Качаю {self.progress * 100:.0f}%", self.note)))
        if self.stage == "ready":
            return "Всё скачано. Нажми: установить и перезапустить"
        if self.stage == "install":
            return "Перезапускаюсь…"
        if self.stage == "error":
            return self.note or "Не получилось. Нажми, чтобы повторить"
        said = self.note.removeprefix(f"{self.current}: ")
        return said[:1].upper() + said[1:]

    # --- рисование ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        now = time.monotonic()
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(body, 28, 28)
        p.fillPath(shape, QColor(T["card"]))
        spot = self.light if self.underMouse() else QPointF(body.right() - 56, body.center().y())
        shine = QRadialGradient(spot, 190)
        for at, alpha in ((0, 34), (1, 0)):
            tint = QColor(T["ac"])
            tint.setAlpha(alpha)
            shine.setColorAt(at, tint)
        p.fillPath(shape, shine)
        p.setPen(QPen(QColor(T["fg"] if self.hasFocus() else T["soft"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)

        fresh = not self.stage and not self.busy and now - self.proud < PROUD
        orb = QRectF(body.right() - 88, body.center().y() - 34, 68, 68)
        caps = font(10)
        caps.setLetterSpacing(caps.SpacingType.AbsoluteSpacing, 1.6)
        p.setFont(caps)
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(24, 27), NAME.upper())
        self.paint_number(p, now)

        quiet = not self.stage and not self.busy
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"] if quiet and self.note.endswith("самая свежая") else
                          T["bad"] if self.stage == "error" else T["ac"]))
        p.drawEllipse(QPointF(28, 98), 3.5, 3.5)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(39, 102), QFontMetricsF(p.font()).elidedText(
            self.words(), Qt.ElideRight, orb.left() - 50))
        self.paint_orb(p, orb, now, fresh)

    def paint_number(self, p, now):
        """Номер версии: меняющиеся цифры прокручиваются, как на счётчике."""
        p.setFont(heading(44))
        metrics = QFontMetricsF(p.font())
        step = max(metrics.horizontalAdvance(d) for d in "0123456789")
        window = QRectF(20, 34, 300, 52)
        p.save()
        p.setClipRect(window)
        p.setPen(QColor(T["fg"]))
        x, old = 24.0, self.was.rjust(len(self.number))
        for n, sign in enumerate(self.number):
            wide = step if sign.isdigit() else metrics.horizontalAdvance(sign)
            t = 1.0 if reduced_motion() else out((now - self.rolled - n * .07) / ROLL)
            before = old[n] if n < len(old) else " "
            if before != sign and t < 1:
                p.drawText(QRectF(x, window.top() - 52 * t, wide, 52), Qt.AlignCenter, before)
                p.drawText(QRectF(x, window.top() + 52 * (1 - t), wide, 52), Qt.AlignCenter, sign)
            else:
                p.drawText(QRectF(x, window.top(), wide, 52), Qt.AlignCenter, sign)
            x += wide
        p.restore()

    def paint_orb(self, p, orb, now, fresh):
        accent = QColor(T["ok"] if fresh else T["ac"])
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["soft"]), 2))
        p.drawEllipse(orb.adjusted(2, 2, -2, -2))
        p.setPen(QPen(accent, 2.6, Qt.SolidLine, Qt.RoundCap))
        ring = orb.adjusted(2, 2, -2, -2)
        if self.busy:                       # дуга бежит по кругу и дышит
            span = 70 + 50 * math.sin(now * 4)
            p.drawArc(ring, int(-now * 330 % 360 * 16), int(-span * 16))
        elif self.stage in ("load", "ready", "install"):
            share = self.shown if self.stage == "load" else 1.0
            p.drawArc(ring, 90 * 16, int(-360 * 16 * min(1.0, share)))
        elif fresh:
            share = 1.0 if reduced_motion() else out((now - self.proud) / .6)
            p.drawArc(ring, 90 * 16, int(-360 * 16 * share))

        core = orb.adjusted(8, 8, -8, -8)
        p.setPen(Qt.NoPen)
        if self.stage == "offer" and not reduced_motion():     # волна: есть что скачать
            wave = now % 1.6 / 1.6
            halo = QColor(accent)
            halo.setAlpha(int(110 * (1 - wave)))
            p.setBrush(halo)
            p.drawEllipse(core.adjusted(-12 * wave, -12 * wave, 12 * wave, 12 * wave))
        if self.isDown():
            core = core.adjusted(2.5, 2.5, -2.5, -2.5)
        elif self.underMouse() and self.isEnabled():
            core = core.adjusted(-1.5, -1.5, 1.5, 1.5)
        p.setBrush(accent)
        p.drawEllipse(core)
        self.paint_sign(p, orb.center(), now, fresh)

    def paint_sign(self, p, centre, now, fresh):
        """Значок в круге: проверить, галочка, скачать или повторить."""
        p.save()
        p.translate(centre)
        p.setPen(QPen(QColor(T["on"]), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.stage in ("offer", "load"):
            if self.stage == "load" and not reduced_motion():     # стрелка падает снова и снова
                step = now % 1.1 / 1.1
                p.translate(0, -6 + 11 * step * step)
                p.setOpacity(min(1.0, step / .35, (1 - step) / .3))
            p.drawLine(QPointF(0, -9), QPointF(0, 8))
            p.drawPolyline([QPointF(-7, 1), QPointF(0, 8), QPointF(7, 1)])
        elif fresh or self.stage == "ready":
            p.drawPolyline([QPointF(-9, 0), QPointF(-3, 6), QPointF(9, -7)])
        else:
            if self.busy:
                p.rotate(now * 440 % 360)
            elif self.underMouse():
                p.rotate(60)
            round_ = QRectF(-9, -9, 18, 18)
            arrow = QPainterPath()
            arrow.arcMoveTo(round_, 0)
            arrow.arcTo(round_, 0, -315)
            arrow.lineTo(9, -4)
            p.drawPath(arrow)
            p.drawPolyline([QPointF(9, -9), QPointF(9, -4), QPointF(4, -4)])
        p.restore()
