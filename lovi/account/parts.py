"""Детали окна входа: заголовок, который зовёт по имени, поля, галочка, главная кнопка."""
import math
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QLineEdit, QVBoxLayout, QWidget

from .. import pace
from .. import typeface
from ..studio import face as letters
from ..smart import halt
from ..widgets import T, animate
from . import half


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


class Title(QWidget):
    """Крупная строка: общее начало стоит на месте, новые буквы проявляются по одной."""
    RISE = .26   # секунд на букву
    GAP = .028   # между соседними

    def __init__(self, text="", size=27):
        super().__init__()
        self.text, self.size_ = text, size
        self.full = size
        self.whole = text   # до сокращения: шире окно — видно больше
        self.births = [0.0] * len(text)
        self.gone, self.gone_at, self.gone_x = "", 0.0, 0.0
        self.setFixedHeight(round(size * 1.35))
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self._step)
        self.setAccessibleName(text)

    def font_(self):
        return typeface.display(self.size_)

    def resizeEvent(self, _):
        self.size_ = self.full if self.width() > 330 else self.full - 4   # узкое окно: чуть мельче
        if self.text != self.whole or self.fit(self.whole) != self.text:
            self.text = self.fit(self.whole)
            self.births = [0.0] * len(self.text)

    def fit(self, text):
        metrics = QFontMetricsF(self.font_())
        if metrics.horizontalAdvance(text) > self.width() > 60:   # длинное имя: с многоточием, «!» на месте
            tail = "!" if text.endswith("!") else ""
            room = self.width() - metrics.horizontalAdvance(tail) - 2
            text = metrics.elidedText(text[:-1] if tail else text, Qt.ElideRight, int(room)) + tail
        return text

    def set_text(self, text):
        self.whole = text
        text, metrics = self.fit(text), QFontMetricsF(self.font_())
        if text == self.text:
            return
        same = 0
        while same < min(len(text), len(self.text)) and text[same] == self.text[same]:
            same += 1
        now = time.monotonic()
        # «!» после имени просто сдвигается, а не мигает на каждой букве
        ends = text[-1:] == "!" == self.text[-1:] and same < len(self.text)
        fresh = [now + i * self.GAP for i in range(len(text) - same)]
        if ends and fresh:
            fresh[-1] = 0.0
        self.gone = self.text[same:-1] if ends else self.text[same:]
        self.gone_at, self.gone_x = now, metrics.horizontalAdvance(self.text[:same])
        self.text, self.births = text, self.births[:same] + fresh
        self.setAccessibleName(self.whole)
        self.clock.start()
        self.update()

    def _step(self):
        if time.monotonic() > max([self.gone_at, *self.births]) + self.RISE + .05:
            self.clock.stop()
            self.gone = ""
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font, now = self.font_(), time.monotonic()
        metrics = QFontMetricsF(font)
        p.setFont(font)
        p.setPen(QColor(T["fg"]))
        base = (self.height() + metrics.ascent() - metrics.descent()) / 2
        if self.gone:
            left = 1 - (now - self.gone_at) / .12
            if left > 0:
                p.setOpacity(left)
                p.drawText(QPointF(self.gone_x, base), self.gone)
        i, n = 0, len(self.text)
        while i < n:   # соседние готовые буквы одним куском: кернинг не прыгает
            k = min(1.0, max(0.0, (now - self.births[i]) / self.RISE))
            j = i + 1
            while k >= 1 and j < n and now - self.births[j] >= self.RISE:
                j += 1
            k = half.ease(k)
            p.setOpacity(k)
            p.drawText(QPointF(metrics.horizontalAdvance(self.text[:i]), base + 7 * (1 - k)),
                       self.text[i:j])
            i = j


class Input(QLineEdit):
    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()   # не доходит до экрана под входом


class Field(QWidget):
    """Поле: значок, ввод, у пароля глаз."""
    HIGH = 52

    def __init__(self, kind, placeholder, value="", secret=False, limit=120):
        super().__init__()
        self.kind, self.wrong, self.glow, self.anim = kind, False, 0.0, None
        self.setFixedHeight(self.HIGH)
        self.setCursor(Qt.IBeamCursor)
        self.input = Input(self)
        self.input.setPlaceholderText(placeholder)
        self.input.setAccessibleName(placeholder)
        self.input.setMaxLength(limit)
        self.input.setText(value)
        self.input.installEventFilter(self)
        self.setFocusProxy(self.input)
        self.eye = None
        if secret:
            self.input.setEchoMode(QLineEdit.Password)
            self.eye = Eye(self)
            self.eye.clicked.connect(self.peek)

    def peek(self):
        hidden = self.input.echoMode() == QLineEdit.Password
        self.input.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
        self.eye.open = hidden
        self.eye.setAccessibleName("Скрыть пароль" if hidden else "Показать пароль")
        self.eye.update()
        self.input.setFocus()

    def mark(self, wrong):
        if self.wrong != wrong:
            self.wrong = wrong
            self.update()

    def eventFilter(self, _, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            halt(self.anim)
            self.anim = animate(self, self.glow, float(event.type() == QEvent.FocusIn), 180, self._glow)
        return False

    def _glow(self, value):
        self.glow = value
        self.update()

    def mousePressEvent(self, event):
        self.input.setFocus()
        event.accept()

    def resizeEvent(self, _):
        self.input.setGeometry(46, 2, self.width() - 46 - (50 if self.eye else 16), self.height() - 4)
        if self.eye:
            self.eye.move(self.width() - 46, (self.height() - 36) // 2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        edge = QColor(T["bad"]) if self.wrong else mix(T["soft"], T["ac"], self.glow * .7)
        p.setPen(QPen(edge, 1.8))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        half.sign(p, self.kind, QRectF(16, self.height() / 2 - 10, 20, 20),
                  mix(T["mu"], T["fg"], self.glow))


class Eye(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.open = False
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName("Показать пароль")

    def enterEvent(self, _):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        half.sign(QPainter(self), "hide" if self.open else "eye", QRectF(8, 8, 20, 20),
                  T["fg" if self.underMouse() else "mu"])


class Fold(QWidget):
    """Строка, которая плавно сворачивается и разворачивается."""

    def __init__(self, inside, gap=9):
        super().__init__()
        self.inside, self.gap, self.share, self.anim = inside, gap, 1.0, None
        inside.setParent(self)
        self.setFixedHeight(self.full())

    def full(self):
        return max(self.inside.minimumHeight(), self.inside.sizeHint().height()) + self.gap

    def resizeEvent(self, _):
        self.inside.setGeometry(0, 0, self.width(), self.full() - self.gap)

    def turn(self, on, soft=True):
        halt(self.anim)
        self.inside.setEnabled(on)   # свёрнутое не ловит Tab
        if not soft or not self.isVisible():
            return self._step(float(on))
        self.anim = animate(self, self.share, float(on), 300, self._step, QEasingCurve.InOutCubic)

    def _step(self, value):
        self.share = value
        self.setFixedHeight(round(self.full() * value))
        self.inside.setVisible(value > .02)


class Check(QAbstractButton):
    """Кружок согласия: галочка дорисовывается от начала к концу."""

    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.share, self.anim = float(on), None
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Принимаю оферту, политику конфиденциальности и правила")
        self.toggled.connect(self._turn)

    def _turn(self, on):
        halt(self.anim)
        self.anim = animate(self, self.share, float(on), 240, self._step, QEasingCurve.OutCubic)

    def _step(self, value):
        self.share = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = self.share
        p.setPen(QPen(mix(T["mu"] if not self.hasFocus() else T["ac"], T["ac"], k), 1.8))
        p.setBrush(mix(T["bg"], T["ac"], k))
        p.drawEllipse(QPointF(13, 13), 10.5, 10.5)
        if k > .02:
            path = QPainterPath(QPointF(8.4, 13.4))
            path.lineTo(11.6, 16.6)
            path.lineTo(17.8, 9.8)
            tick(p, path, k, QColor(T["on"]), 2.2)


def tick(p, path, share, colour, width):
    """Линия пути, пройденная на share."""
    line = QPainterPath(path.pointAtPercent(0))
    for i in range(1, 25):
        line.lineTo(path.pointAtPercent(path.percentAtLength(path.length() * share * i / 24)))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(line)


class Go(QAbstractButton):
    """Главная кнопка: слова, ожидание."""

    def __init__(self, text, slot):
        super().__init__()
        self.setText(text)
        self.setAccessibleName(text)
        self.setFixedHeight(52)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.wait, self.warm, self.anim = False, 0.0, None
        self.clicked.connect(lambda _=False: slot())
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)

    def say(self, text):
        self.setText(text)
        self.setAccessibleName(text)
        self.update()

    def spin(self, on):
        self.wait = on
        self.clock.start() if on else self.clock.stop()
        self.update()

    def _heat(self, on):
        halt(self.anim)
        self.anim = animate(self, self.warm, float(on), 160, self._warm)

    def _warm(self, value):
        self.warm = value
        self.update()

    def enterEvent(self, _):
        self._heat(True)

    def leaveEvent(self, _):
        self._heat(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = max(self.warm, float(self.hasFocus()))
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["fg"], T["ac"], k))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
        ink = mix(T["bg"], T["on"], k)
        if self.wait:
            box = QRectF(self.width() / 2 - 10, self.height() / 2 - 10, 20, 20)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ink, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, round(-time.monotonic() * 450 % 360 * 16), 270 * 16)
            return
        p.setFont(letters(15, 700))
        p.setPen(ink)
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class Soft(QAbstractButton):
    """Тихая кнопка на подложке: значок и слова."""

    def __init__(self, kind, text, slot):
        super().__init__()
        self.kind = kind
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda _=False: slot())
        self.say(text)

    def say(self, text):
        if self.text() == text:
            return
        self.setText(text)
        self.setAccessibleName(text)
        self.setFixedSize(self.sizeHint())
        self.update()

    def sizeHint(self):
        wide = QFontMetricsF(letters(13, 600)).horizontalAdvance(self.text())
        return QSize(math.ceil(wide) + (56 if self.kind else 32), 38)

    def enterEvent(self, _):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.isEnabled() and (self.underMouse() or self.hasFocus())
        ink = QColor(T["ac" if hot else "fg" if self.isEnabled() else "mu"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 19, 19)
        if self.kind:
            half.sign(p, self.kind, QRectF(15, (self.height() - 18) / 2, 18, 18), ink)
        p.setFont(letters(13, 600))
        p.setPen(ink)
        p.drawText(QRectF(self.rect()).adjusted(40 if self.kind else 0, 0, -14 if self.kind else 0, 0),
                   Qt.AlignVCenter | (Qt.AlignLeft if self.kind else Qt.AlignHCenter), self.text())


def stack(parent):
    box = QVBoxLayout(parent)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(0)
    return box
