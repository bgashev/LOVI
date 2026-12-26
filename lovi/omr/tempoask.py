"""Темпа на листе нет: спрашиваем, в каком играть. Можно подвинуть, настучать и сразу послушать."""
import time

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import typeface
from ..account import half
from ..account.parts import Go, Soft, Title
from ..metro.engine import tap_tempo
from ..showcase import GlassSegmented, glass_lens
from ..smart import halt
from ..widgets import T, animate, groove, label

LOW, HIGH = 40, 208
SPEEDS = (("slow", "Медленно", 60), ("calm", "Спокойно", 84), ("brisk", "Подвижно", 116), ("fast", "Быстро", 152))
half.SIGNS.setdefault("tap", '<path d="M9 11V5.500a1.800 1.800 0 0 1 3.600 0V11l4.900 1a2.200 2.200 0 0 1 1.700 2.600l-.8 3.700A3.400 3.400 0 0 1 15 21h-2.300a4 4 0 0 1-3.200-1.600L5.600 14.400a1.600 1.600 0 0 1 2.500-2z"/>')
half.SIGNS.setdefault("play", '<path d="M8 5.500l10 6.500-10 6.500z"/>')
half.SIGNS.setdefault("stop", '<rect x="7" y="7" width="10" height="10" rx="2"/>')


def close_to(bpm):
    return min(SPEEDS, key=lambda one: abs(one[2] - bpm))[0]


class Slide(QWidget):
    """Ползунок «Стекло», по умолчанию от 40 до 208 ударов."""
    moved = Signal(int)

    def __init__(self, value, low=LOW, high=HIGH, name="Темп, ударов в минуту"):
        super().__init__()
        self.low, self.high = low, high
        self.value, self.shown, self.anim = value, float(value), None
        self.setFixedHeight(40)
        self.setMaximumWidth(260)                 # длинный ползунок неудобно вести
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(name)

    def set(self, value, soft=True):
        value = max(self.low, min(self.high, int(value)))
        if value == self.value:
            return
        self.value = value
        halt(self.anim)
        if soft and self.isVisible():
            self.anim = animate(self, self.shown, float(value), 260, self._show, QEasingCurve.OutCubic)
        else:
            self._show(float(value))
        self.moved.emit(value)

    def _show(self, value):
        self.shown = value
        self.update()

    def _at(self, x):
        return round(self.low + (self.high - self.low) * max(0.0, min(1.0, (x - 24) / max(1, self.width() - 48))))

    def mousePressEvent(self, event):
        self.set(self._at(event.position().x()))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.set(self._at(event.position().x()), False)

    def wheelEvent(self, event):
        self.set(self.value + (1 if event.angleDelta().y() > 0 else -1))
        event.accept()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Down: -1, Qt.Key_Right: 1, Qt.Key_Up: 1, Qt.Key_PageUp: 10, Qt.Key_PageDown: -10}.get(event.key())
        if step is None:
            return super().keyPressEvent(event)
        self.set(self.value + step)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        groove(p, box, 20)
        x = 24 + (box.width() - 48) * (self.shown - self.low) / (self.high - self.low)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(20, 18, max(0.0, x - 20), 4), 2, 2)
        glass_lens(p, QRectF(x - 21, 4, 42, 32), 16)


class TempoAsk(QWidget):
    """Карточка поверх нот. Закрыли — играет в темпе 100, его всегда можно поменять в «Песне»."""
    changed = Signal(int)     # новый темп: если играет, продолжить уже в нём
    listen = Signal(bool)
    done = Signal(int)
    WIDE, HIGH_ = 452, 316

    def __init__(self, page, bpm=100):
        super().__init__(page)
        self.shade, self.playing, self.taps = 0.0, False, []
        self.setAccessibleName("Темп на листе не указан")
        self.setFocusPolicy(Qt.StrongFocus)
        self.card = QWidget(self)
        self.card.setFixedSize(self.WIDE, self.HIGH_)
        box = QVBoxLayout(self.card)
        box.setContentsMargins(26, 22, 26, 22)
        box.setSpacing(0)
        head = Title("В каком темпе играть?", 22)
        box.addWidget(head)
        box.addWidget(label("На листе темп не напечатан", "muted"))
        box.addStretch(1)
        self.number = Beat(bpm)
        box.addWidget(self.number)
        box.addSpacing(8)
        self.slide = Slide(bpm)
        self.slide.moved.connect(self.moved)
        box.addWidget(self.slide, 0, Qt.AlignHCenter)
        self.slide.setMinimumWidth(260)
        box.addSpacing(12)
        self.kinds = GlassSegmented([(k, name) for k, name, _ in SPEEDS], close_to(bpm), 100, 38)
        self.kinds.changed.connect(self.picked)
        box.addWidget(self.kinds, 0, Qt.AlignLeft)
        box.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.tap = Soft("tap", "Настучать", self.tapped)
        self.play = Soft("play", "Послушать", self.toggle)
        self.go = Go("Готово", self.finish)
        for item in (self.tap, self.play):
            item.setFixedHeight(42)
            row.addWidget(item)
        self.go.setFixedHeight(42)
        row.addWidget(self.go, 1)
        box.addLayout(row)
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(160)
        self.clock.timeout.connect(lambda: self.changed.emit(self.slide.value))
        page.installEventFilter(self)
        self.place()
        self.show()
        self.raise_()
        self.slide.setFocus()
        animate(self, 0.0, 1.0, 320, self.rise, QEasingCurve.OutCubic)

    # --- значение -----------------------------------------------------------------------
    def moved(self, value):
        self.number.set(value)
        kind = close_to(value)
        if self.kinds.key() != kind:
            self.kinds.blockSignals(True)
            self.kinds.select(kind)
            self.kinds.blockSignals(False)
        self.clock.start()

    def picked(self, key):
        self.slide.set(next(v for k, _, v in SPEEDS if k == key))

    def tapped(self):
        """Стучим по кнопке или пробелом: темп по последним ударам."""
        now = time.monotonic()
        self.number.knock()
        self.taps, bpm = tap_tempo(self.taps, now)
        if bpm:
            self.slide.set(bpm)

    def toggle(self):
        self.sound(not self.playing)
        self.listen.emit(self.playing)

    def sound(self, on):
        self.playing = on
        self.play.kind = "stop" if on else "play"
        self.play.say("Стоп" if on else "Послушать")
        self.play.setFixedHeight(42)
        self.play.update()

    def finish(self):
        self.parentWidget().removeEventFilter(self)
        self.done.emit(self.slide.value)
        animate(self, self.shade, 0.0, 200, self.rise, QEasingCurve.InCubic, self.deleteLater)

    # --- вид ------------------------------------------------------------------------------
    def place(self):
        self.setGeometry(self.parentWidget().rect())
        self.card.move((self.width() - self.WIDE) // 2, (self.height() - self.HIGH_) // 2 + round(16 * (1 - self.shade)))

    def rise(self, value):
        self.shade = value
        self.place()
        self.update()

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            self.place()
        return False

    def keyPressEvent(self, event):
        event.accept()
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.finish()
        elif event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.tapped()

    def mousePressEvent(self, event):
        event.accept()
        if not self.card.geometry().contains(event.position().toPoint()):
            self.finish()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        veil = QColor(0, 0, 0, round(96 * self.shade))
        p.fillRect(self.rect(), veil)
        p.setOpacity(self.shade)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.card.geometry()), 28, 28)


class Beat(QWidget):
    """Крупное число и точка, которая качается в этом темпе: видно ещё до звука."""

    def __init__(self, bpm):
        super().__init__()
        self.bpm, self.since, self.hit = bpm, time.monotonic(), 0.0
        self.setFixedHeight(48)
        self.clock = QTimer(self)
        from .. import pace
        pace.tune(self.clock)
        self.clock.timeout.connect(self.update)

    def set(self, bpm):
        now = time.monotonic()
        phase = (now - self.since) * self.bpm / 60 % 1
        self.bpm = bpm
        self.since = now - phase * 60 / bpm       # темп сменился, а маятник не дёрнулся
        self.update()

    def knock(self):
        self.since = time.monotonic()

    def showEvent(self, _):
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(T["fg"]))
        p.setFont(typeface.display(38))
        p.drawText(QRectF(0, 0, 110, 48), Qt.AlignVCenter | Qt.AlignLeft, str(self.bpm))
        wide = p.fontMetrics().horizontalAdvance(str(self.bpm))
        p.setPen(QColor(T["mu"]))
        p.setFont(typeface.display(13))
        p.drawText(QRectF(wide + 10, 10, 160, 32), Qt.AlignVCenter | Qt.AlignLeft, "ударов в минуту")
        beat = (time.monotonic() - self.since) * self.bpm / 60
        glow = max(0.0, 1 - (beat % 1) * 2.6)
        n = int(beat) % 4
        for k in range(4):
            on = glow if k == n else 0.0
            tone = QColor(T["ac"]) if k == n else QColor(T["soft"])
            tone.setAlphaF(.35 + .65 * on if k == n else 1)
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            r = 5 + 2.5 * on
            x = self.width() - 12 - (3 - k) * 22
            p.drawEllipse(QRectF(x - r, 24 - r, 2 * r, 2 * r))
