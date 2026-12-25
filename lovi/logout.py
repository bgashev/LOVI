"""Выход везде: подтверждение долгим удержанием и анимация «Воронка»."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import pace
from .intro import back, clamp, ease_out, mix
from .sites import draw_mark, face, renderer
from .widgets import T, button, window_shape

HOLD, LENGTH = 1.5, 3.0
CARD_W, CARD_H = 440, 344


def places(count):
    tail = count % 100
    if tail % 10 == 1 and tail != 11:
        return f"{count} площадку"
    if tail % 10 in (2, 3, 4) and tail not in (12, 13, 14):
        return f"{count} площадки"
    return f"{count} площадок"


class HoldButton(QAbstractButton):
    """Срабатывает только после удержания: заливка расходится из центра."""
    held = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.value, self.down, self.fired = 0.0, False, False
        self.setText("Удерживай, чтобы выйти")
        self.setAccessibleName(self.text())
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def advance(self, seconds):
        if self.fired:
            return
        step = seconds / HOLD if self.down else -seconds * 2.5
        self.value = max(0.0, min(1.0, self.value + step))
        self.update()
        if self.value >= 1:
            self.fired, self.down = True, False
            self.held.emit()

    def press(self, on):
        self.down = on and not self.fired
        self.parent().update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press(True)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if not event.isAutoRepeat():
                self.press(True)
        else:
            event.ignore()

    def keyReleaseEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if not event.isAutoRepeat():
                self.press(False)
        else:
            event.ignore()

    def focusOutEvent(self, event):
        self.press(False)
        super().focusOutEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        pill = QPainterPath()
        pill.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.fillPath(pill, QColor(T["soft"]))
        if self.value > 0:
            p.save()
            p.setClipPath(pill)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            radius = self.value * self.width() * .55
            p.drawEllipse(rect.center(), radius, radius)
            p.restore()
        if self.hasFocus():
            p.setPen(QPen(QColor(T["fg"]), 1.5))
            p.drawPath(pill)
        p.setPen(QColor(T["fg"]))
        p.setFont(face(15))
        p.drawText(rect, Qt.AlignCenter, self.text())


class LogoutVeil(QWidget):
    confirmed = Signal()  # удержали до конца: пора удалять куки
    finished = Signal()

    def __init__(self, parent, names, radius):
        shot = parent.grab()  # снимок до появления самой шторки
        super().__init__(parent)
        self.names, self.radius = list(names), radius
        # дешёвое размытие: сильно уменьшить и растянуть обратно
        self.shot = shot.scaled(max(1, shot.width() // 9), max(1, shot.height() // 9),
                                Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.icons = [self.stamp(name) for name in self.names]
        self.t = 0.0          # время анимации очистки
        self.running = False
        self.over = False
        self.shown_for = 0.0  # выезд карточки
        self.touched = False
        self.last = None

        self.hold = HoldButton(self)
        self.hold.held.connect(self.start)
        self.cancel = button("Нет, оставить", "", self.dismiss)
        self.cancel.setParent(self)
        self.cancel.setFocusPolicy(Qt.StrongFocus)
        self.setGeometry(parent.rect())
        self.place()
        self.show()
        self.raise_()
        self.cancel.setFocus()  # по умолчанию безопасный выбор

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        pace.tune(self.timer).start()

    @staticmethod
    def stamp(name):
        pix = QPixmap(192, 192)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(4, 4)
        draw_mark(p, QRectF(0, 0, 48, 48), name, renderer(name))
        p.end()
        return pix

    # --- ход ----------------------------------------------------------------
    def step(self):
        now = time.monotonic()
        passed = 0.0 if self.last is None else min(.05, now - self.last)
        self.last = now
        if self.running:
            self.t = now - self.started
            if self.t >= LENGTH:
                self.dismiss()
                return
        else:
            self.shown_for += passed
            self.touched = self.touched or self.hold.down
            self.hold.advance(passed)
            if not self.running:
                self.place()
        self.update()

    def start(self):
        if self.running:
            return
        self.running, self.started = True, time.monotonic()
        self.hold.hide()
        self.cancel.hide()
        self.setFocus()
        self.confirmed.emit()  # удаление настоящее и сразу, дальше только картинка

    def dismiss(self):
        if self.over:
            return
        self.over = True
        if hasattr(self, "timer"):
            self.timer.stop()
        self.hide()
        self.finished.emit()
        self.deleteLater()

    # --- расположение и ввод ------------------------------------------------
    def card(self):
        rise = 26 * (1 - back(clamp(self.shown_for, 0, .45)))
        return QRectF((self.width() - CARD_W) / 2, (self.height() - CARD_H) / 2 + rise,
                      CARD_W, CARD_H)

    def place(self):
        card = self.card()
        self.hold.setGeometry(round(card.x() + 26), round(card.y() + 202), CARD_W - 52, 60)
        width = self.cancel.sizeHint().width() + 12
        self.cancel.setGeometry(round(card.center().x() - width / 2), round(card.y() + 292),
                                width, 32)

    def resizeEvent(self, _):
        self.place()

    def focusNextPrevChild(self, _):
        if not self.running:
            (self.cancel if self.hold.hasFocus() else self.hold).setFocus(Qt.TabFocusReason)
        return True

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and not self.running:
            self.dismiss()

    def mousePressEvent(self, event):
        event.accept()

    def mouseDoubleClickEvent(self, event):
        event.accept()

    # --- рисунок ------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setClipPath(window_shape(self.rect(), self.radius))
        if self.running:
            self.paint_funnel(p)
        else:
            self.paint_ask(p)

    def backdrop(self, p):
        p.drawPixmap(self.rect(), self.shot)
        p.fillRect(self.rect(), QColor(11, 10, 9, 184))

    def paint_ask(self, p):
        self.backdrop(p)
        card = self.card()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 30, 30)

        p.setPen(QColor(T["fg"]))
        p.setFont(face(25))
        p.drawText(QRectF(card.x(), card.y() + 24, CARD_W, 34), Qt.AlignCenter,
                   "Точно выйти везде?")
        what = (f"Потом придётся заново входить в {places(len(self.names))}." if self.names
                else "Сохранённые в браузере LOVI куки будут стёрты.")
        text = face(14)
        text.setWeight(text.Weight.Normal)
        p.setFont(text)
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.x() + 30, card.y() + 66, CARD_W - 60, 48),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   "Куки удалятся с этого компьютера. " + what)

        left = card.center().x() - (len(self.icons) * 50 - 8) / 2
        for i, icon in enumerate(self.icons):
            p.drawPixmap(QRectF(left + i * 50, card.y() + 134, 42, 42), icon,
                         QRectF(icon.rect()))

        if self.hold.down:
            hint = "Не отпускай…"
        elif self.touched:
            hint = "Передумал? Бывает."
        else:
            hint = "Держи полторы секунды"
        text.setPixelSize(12)
        p.setFont(text)
        p.drawText(QRectF(card.x(), card.y() + 267, CARD_W, 20), Qt.AlignCenter, hint)

    def paint_funnel(self, p):
        t = self.t
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        zoom = max(.85, min(1.8, min(w / 900, h / 620)))
        fade, boom, end = clamp(t, 0, .3), clamp(t, 1.95, 2.35), clamp(t, 2.65, LENGTH)
        accent = QColor(T["ac"])
        if fade < 1:
            self.backdrop(p)
        p.setOpacity(fade * (1 - end))  # в конце проступает уже чистое окно
        p.fillRect(self.rect(), QColor(T["bg"]))
        p.save()
        p.translate(cx, cy)
        p.scale(zoom, zoom)

        hole = back(clamp(t, .2, .7)) * (1 - clamp(t, 1.75, 1.98) ** 3)
        if hole > 0:
            p.setBrush(Qt.NoBrush)
            for ring in range(5):
                radius = (34 + ring * 34) * hole
                p.setOpacity((.75 - ring * .12) * (1 - end) * fade)
                p.setPen(QPen(accent, 7 - ring))
                turn = t * (7 - ring) + ring
                p.drawArc(QRectF(-radius, -radius, 2 * radius, 2 * radius),
                          round(-math.degrees(turn) * 16), round(-math.degrees(4) * 16))
            p.setOpacity((1 - end) * fade)
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            p.drawEllipse(QPointF(0, 0), 18 * hole, 18 * hole)

        count = len(self.icons)
        gap = min(.13, .4 / max(1, count - 1))  # все успевают провалиться до вспышки
        for j, icon in enumerate(self.icons):
            grow = back(clamp(t, .1 + j * gap / 2, .55 + j * gap / 2))
            pull = clamp(t, .65 + j * gap, 1.55 + j * gap) ** 3
            if pull >= 1 or grow <= 0:
                continue
            for echo in range(5, -1, -1):  # хвост из отстающих копий
                if echo and pull <= 0:
                    continue
                k = max(0.0, pull - echo * .028)
                angle = j / count * math.tau - math.pi / 2 + k * 8 + t * .4
                far = 230 * (1 - k)
                r = 44 * grow * (1 - k * .85)
                p.save()
                p.setOpacity((.13 if echo else 1) * (1 - end))
                p.translate(math.cos(angle) * far * 1.5, math.sin(angle) * far * .82)
                p.rotate(math.degrees(k * 9))
                p.drawPixmap(QRectF(-r, -r, 2 * r, 2 * r), icon, QRectF(icon.rect()))
                p.restore()

        if 0 < boom < 1:
            p.setOpacity((1 - boom) * (1 - end))
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            radius = ease_out(boom) * math.hypot(w, h) / 2 / zoom * 1.05
            p.drawEllipse(QPointF(0, 0), radius, radius)
            for i in range(40):
                angle = i / 40 * math.tau
                far = ease_out(boom) * (150 + 300 * (abs(math.sin(i * 91.7)) * 437 % 1))
                dot = 7 * (1 - boom) + 1
                p.drawEllipse(QPointF(math.cos(angle) * far, math.sin(angle) * far), dot, dot)

        pop = clamp(t, 2.1, 2.45)
        if pop > 0:
            s = back(pop)
            p.save()
            p.setOpacity(1 - end)
            p.translate(0, -46)
            p.scale(s, s)
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            p.drawEllipse(QPointF(0, 0), 46, 46)
            p.setPen(QPen(QColor(T["on"]), 8.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(-19, 1), QPointF(-5, 16), QPointF(21, -13)])
            p.restore()
        words = clamp(t, 2.2, 2.55) * (1 - end)
        if words > 0:
            p.setOpacity(words)
            p.setPen(QColor(T["fg"]))
            p.setFont(face(44))
            p.drawText(QRectF(-300, mix(44, 20, back(words)), 600, 60), Qt.AlignCenter,
                       "Следов нет")
        p.restore()
