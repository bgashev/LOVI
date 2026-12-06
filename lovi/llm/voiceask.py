"""Окно «Нужен голос»: выбрать, каким голосом говорить, и скачать его прямо здесь.

Карточка по центру с тёмной вуалью, как у окна распознавания речи. Список — готовые голоса
(без клона), у каждого вес и кнопка «Скачать»; когда голос скачан, окно закрывается и
действие (созвон, чтение вслух) продолжается само."""
from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..parts import font
from ..widgets import T
from . import lens, media

WIDE = 440


def choices(kazakh=False, only=None):
    """Голоса, которые можно предложить: без клона; казахский текст — только казахский.
    only — ограничить ключами (для созвона: только голоса LOVI, то есть Supertonic)."""
    found = [m for m in media.VOICE if m.get("engine") != "clone"]
    if only:
        return [m for m in found if m["key"] in only]
    return [m for m in found if (m["key"] == "issai") == bool(kazakh)] or found


class Row(QWidget):
    def __init__(self, model, ask):
        super().__init__()
        self.model, self.ask = model, ask
        self.setFixedHeight(58)
        self.share = None
        self.button = lens.Capsule("Скачать", lambda: ask.pick(model["key"]), "ink", height=34, wide=112)
        box = QHBoxLayout(self)
        box.setContentsMargins(14, 0, 12, 0)
        box.addStretch()
        box.addWidget(self.button)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(lens.tint("fg", .13), 1))
        p.setBrush(lens.tint("fg", .05))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 18, 18)
        title, about = self.model["name"], self.model["about"]
        if self.model["key"] == "supertonic":   # здесь живут LOVIENNA, LOVIER и остальные
            title, about = "Голоса LOVI · 10 голосов", "LOVIENNA, LOVIER, Alma, Nora, Vera, Leo и другие"
        gb = self.model["gb"]
        weight = f"{gb * 1000:.0f} МБ" if gb < 1 else f"{gb:.1f} ГБ"
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13, True))
        p.drawText(QRectF(16, 8, self.width() - 150, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{title}  ·  {weight}")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        about = QFontMetrics(font(11, False)).elidedText(about, Qt.ElideRight, self.width() - 150)
        p.drawText(QRectF(16, 30, self.width() - 150, 20), Qt.AlignLeft | Qt.AlignVCenter, about)
        if self.share is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(lens.tint("fg", .1))
            p.drawRoundedRect(QRectF(16, self.height() - 6, self.width() - 32, 3), 1.5, 1.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(16, self.height() - 6, (self.width() - 32) * self.share, 3), 1.5, 1.5)
        p.end()


class VoiceCard(QWidget):
    def __init__(self, owner, kazakh, only=None):
        super().__init__(owner)
        self.setFixedWidth(WIDE)
        self.rows = [Row(m, owner) for m in choices(kazakh, only)]
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 70, 22, 20)
        column.setSpacing(8)
        for row in self.rows:
            column.addWidget(row)
        self.close_btn = lens.Capsule("Не сейчас", owner.closed, "bare", height=38, wide=120)
        tail = QHBoxLayout()
        tail.addStretch()
        tail.addWidget(self.close_btn)
        tail.addStretch()
        column.addSpacing(6)
        column.addLayout(tail)
        self.head = QLabel("Выбери голос", self)
        self.head.setGeometry(0, 22, WIDE, 28)
        self.head.setAlignment(Qt.AlignCenter)
        self.head.setFont(font(18))
        self.head.setStyleSheet(f"color:{T['fg']};background:transparent")
        self.adjustSize()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(lens.tint("fg", .14), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 26, 26)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(24, 50, WIDE - 48, 18), Qt.AlignCenter,
                   "Голос скачивается один раз и потом работает без интернета")
        p.end()


class VoiceAsk(QWidget):
    chosen = Signal(str)       # какой голос скачать
    cancelled = Signal()       # нажали «Отменить» во время скачивания
    dismissed = Signal()

    def __init__(self, page, kazakh=False, only=None):
        super().__init__(page.stack)
        self.setGeometry(page.stack.rect())
        self.card = VoiceCard(self, kazakh, only)
        self.busy = None
        self.place()
        page.stack.installEventFilter(self)
        self.show()
        self.raise_()

    def place(self):
        self.card.move((self.width() - self.card.width()) // 2,
                       max(10, (self.height() - self.card.height()) // 2 - 10))

    def pick(self, key):
        if self.busy:
            return
        self.busy = key
        for row in self.card.rows:
            mine = row.model["key"] == key
            row.share = 0.0 if mine else None
            row.button.setEnabled(mine)
            row.button.setText("Отменить · 0 %" if mine else "Скачать")
            if mine:
                row.button.clicked.disconnect()
                row.button.clicked.connect(lambda _=False: self.cancelled.emit())
            row.update()
        self.card.close_btn.setText("Скрыть")
        self.chosen.emit(key)

    def progress(self, share):
        for row in self.card.rows:
            if row.share is not None:
                row.share = share
                row.button.setText(f"Отменить · {int(share * 100)} %")
                row.update()

    def reset(self):
        """Скачивание остановили или оно не удалось: снова можно выбрать."""
        self.busy = None
        for row in self.card.rows:
            row.share = None
            row.button.setEnabled(True)
            row.button.setText("Скачать")
            try:
                row.button.clicked.disconnect()
            except RuntimeError:
                pass
            row.button.clicked.connect(lambda _=False, k=row.model["key"]: self.pick(k))
            row.update()
        self.card.close_btn.setText("Не сейчас")

    def closed(self):
        if self.busy:
            return self.hide()   # скачивание идёт дальше в фоне
        self.dismissed.emit()
        self.close_up()

    def close_up(self):
        if isValid(self.parent()):
            self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def eventFilter(self, watched, event):
        if watched is self.parent() and event.type() == QEvent.Resize:
            self.setGeometry(self.parent().rect())
            self.place()
        return False

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(20, 16, 14, 92))
        p.end()

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.closed()
