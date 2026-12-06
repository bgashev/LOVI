"""Окно «Скачать модель распознавания речи»: карточка по центру с кольцом вокруг микрофона.

Тёмная вуаль поверх страницы LOVI AI, посередине тихая карточка. Пока модель качается, кольцо
на значке бежит, а главная кнопка превращается в «Отменить · N %»."""
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..parts import font
from ..widgets import T
from . import lens

WIDE, HIGH = 340, 318


class SpeechCard(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setFixedSize(WIDE, HIGH)
        self.share = None      # None — ещё не качаем
        self.head, self.note = "Голосовой ввод", ""
        self.main = lens.Capsule("Скачать", owner.accepted.emit, "ink", height=40, wide=150)
        self.side = lens.Capsule("Не сейчас", owner.closed, "bare", height=40, wide=110)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        row.addWidget(self.main)
        row.addWidget(self.side)
        row.addStretch()
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 0, 24, 24)
        column.addStretch()
        column.addLayout(row)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(lens.tint("fg", .14), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(box, 26, 26)
        centre = QPointF(WIDE / 2, 62)
        ring = QRectF(centre.x() - 29, centre.y() - 29, 58, 58)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(lens.tint("fg", .13), 3))
        p.drawEllipse(ring)
        if self.share is not None:
            p.setPen(QPen(QColor(T["ac"]), 3.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, -int(max(.02, self.share) * 360 * 16))
        lens.draw(p, "mic", centre, 26, QColor(T["fg"]), 2)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(18))
        p.drawText(QRectF(20, 108, WIDE - 40, 28), Qt.AlignCenter, self.head)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(32, 142, WIDE - 64, 56), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   self.note)
        if self.share is None:
            x = 0.0
            chips = ["RU", "KZ", "EN", "≈ 520 МБ"]
            metrics = QFontMetrics(font(11))
            widths = [metrics.horizontalAdvance(c) + 22 for c in chips]
            x = (WIDE - sum(widths) - 6 * (len(chips) - 1)) / 2
            p.setFont(font(11))
            for text, wide in zip(chips, widths):
                spot = QRectF(x, 206, wide, 26)
                p.setPen(QPen(lens.tint("fg", .13), 1))
                p.setBrush(lens.tint("fg", .05))
                p.drawRoundedRect(spot, 13, 13)
                p.setPen(QColor(T["fg"]))
                p.drawText(spot, Qt.AlignCenter, text)
                x += wide + 6
        p.end()


class SpeechAsk(QWidget):
    accepted = Signal()
    cancelled = Signal()      # нажали «Отменить» во время скачивания
    dismissed = Signal()      # закрыли, не скачивая (или после готово)

    def __init__(self, page):
        super().__init__(page.stack)
        self.setGeometry(page.stack.rect())
        self.card = SpeechCard(self)
        self.card.note = ("Нужна модель распознавания речи. Скачать один раз, дальше всё работает "
                          "без интернета.")
        self.place()
        page.stack.installEventFilter(self)
        self.show()
        self.raise_()
        self.card.main.setFocus()

    def closed(self):
        if self.card.share is not None:
            return self.cancelled.emit()
        self.dismissed.emit()
        self.close_up()

    def close_up(self):
        self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def place(self):
        self.card.move((self.width() - WIDE) // 2, max(10, (self.height() - HIGH) // 2 - 10))

    def eventFilter(self, watched, event):
        if watched is self.parent() and event.type() == QEvent.Resize:
            self.setGeometry(self.parent().rect())
            self.place()
        return False

    def start(self):
        """«Скачать» нажато: показать ход."""
        self.card.share = 0.0
        self.card.head = "Скачиваю модель…"
        self.card.note = "Можно закрыть окно: загрузка идёт в фоне, а микрофон заработает сам."
        self.card.main.setText("Отменить · 0 %")
        self.card.main.clicked.disconnect()
        self.card.main.clicked.connect(lambda _=False: self.cancelled.emit())
        self.card.side.setText("Скрыть")
        self.card.side.clicked.disconnect()
        self.card.side.clicked.connect(lambda _=False: self.hide_only())
        self.card.update()

    def hide_only(self):
        self.hide()

    def progress(self, share):
        if self.card.share is None:
            return
        self.card.share = share
        self.card.main.setText(f"Отменить · {int(share * 100)} %")
        self.card.update()

    def finish(self, error=""):
        self.close_up()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(20, 16, 14, 92))
        p.end()

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.closed()
