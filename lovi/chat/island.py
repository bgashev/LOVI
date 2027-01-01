"""«Островок»: непрочитанные в правом нижнем углу окна LOVI. Свёрнут — ровный круг с числом,
на новое сообщение разворачивается влево с именем и текстом."""
from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .toast import DIM, NIGHT, PALE

SIZE, WIDEST, EDGE, SHADE, HOLD = 44, 320, 16, 6, 3200


class Island(QWidget):
    def __init__(self, window, hub):
        super().__init__(window)
        self.hub = hub
        self.count, self.pid, self.name, self.line = 0, "", "", ""
        self.share = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.flow = QVariantAnimation(self)
        self.flow.setDuration(420)
        self.flow.setEasingCurve(QEasingCurve.OutCubic)
        self.flow.valueChanged.connect(self.step)
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.timeout.connect(lambda: self.grow(0.0))
        self.watch = QTimer(self)             # открыли чат — островок уходит
        self.watch.setInterval(300)
        self.watch.timeout.connect(self.refresh)
        window.installEventFilter(self)
        self.hide()

    def reading(self):
        page = getattr(getattr(self.hub.host, "tools", None), "pages", {}).get("chat")
        return bool(page and page.isVisible())

    def total(self):
        engine = self.hub.engine
        with engine.lock:
            return sum(p.unread for p in [*engine.peers.values(), *engine.groups.values()])

    def refresh(self):
        self.count = self.total()
        if not self.count:
            self.watch.stop()
            self.hide()
            return
        self.watch.start()
        if self.reading():
            self.hide()
        elif not self.isVisible():
            self.share = 0.0
            self.place()
            self.show()
        self.raise_()
        self.update()

    def tell(self, pid, name, line):
        self.pid, self.name, self.line = pid, name, line
        self.setAccessibleName(f"{name}: {line}")
        self.refresh()
        if self.isVisible():
            self.grow(1.0)
            self.hold.start(HOLD)

    def full(self):
        words = max(QFontMetricsF(face(12, 800)).horizontalAdvance(self.name),
                    QFontMetricsF(face(11, 500)).horizontalAdvance(self.line))
        return max(190.0, min(WIDEST, words + SIZE + 30))

    def grow(self, to):
        self.flow.stop()
        self.flow.setStartValue(float(self.share))
        self.flow.setEndValue(float(to))
        self.flow.start()

    def step(self, value):
        self.share = float(value)
        self.place()

    def place(self):
        """Правый край стоит на месте, растём влево."""
        window = self.parentWidget()
        wide = round(SIZE + (self.full() - SIZE) * self.share) if self.pid else SIZE
        wide = min(wide, window.width() - 2 * EDGE)
        self.setGeometry(window.width() - EDGE - wide, window.height() - EDGE - SIZE, wide, SIZE + SHADE)
        self.update()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and self.isVisible():
            self.place()
        return False

    def enterEvent(self, _):
        if self.pid:
            self.hold.stop()
            self.grow(1.0)

    def leaveEvent(self, _):
        if self.share:
            self.hold.start(900)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        engine = self.hub.engine
        pid = self.pid if engine.chat(self.pid) and engine.chat(self.pid).unread else next(
            (p.id for p in [*engine.peers.values(), *engine.groups.values()] if p.unread), "")
        self.hide()
        if pid:
            self.hub.open(pid)

    def paintEvent(self, _):
        p = painter(self)
        pill = QRectF(0, 0, self.width(), SIZE)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 45))
        p.drawRoundedRect(pill.translated(0, 4), SIZE / 2, SIZE / 2)
        p.setBrush(QColor(NIGHT))
        p.drawRoundedRect(pill, SIZE / 2, SIZE / 2)
        dot = QRectF(pill.right() - SIZE + 7, 7, SIZE - 14, SIZE - 14)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(dot)
        text(p, dot, "99+" if self.count > 99 else str(self.count), 12 if self.count < 100 else 9, "#FFFFFF", 800)
        room = self.width() - SIZE - 18
        if self.share > .35 and room > 30:
            p.setOpacity(min(1.0, (self.share - .35) / .5))
            text(p, QRectF(16, 6, room, 16), self.name, 12, PALE, 800, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(16, 22, room, 16), self.line, 11, DIM, 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
