"""Первый запуск: оферта, конфиденциальность и правила. Пока не приняты, программа
закрыта этим экраном, а статистика не отправляется."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from . import pace
from . import legal
from .account import face, half
from .account.parts import Check, Go, Title, stack
from .llm.swarm import Cloud
from .studio import face as letters
from .widgets import T, label

VERSION = "2026-12-26"  # редакция документов (legal.py); сменится — спросим заново
SITE = "https://lovi.voob.kz/"
DOCS = legal.DOCS
POINT = ("Файлы обрабатываются на твоём компьютере. Анонимная статистика включена, "
         "выключить: Настройки → «Система».")


def accepted(settings):
    return settings.get("terms") == VERSION


class Paper(QAbstractButton):
    """Строка-документ: значок, название, стрелка."""

    def __init__(self, title, slot):
        super().__init__()
        self.setText(title)
        self.setAccessibleName(title)
        self.setFixedHeight(52)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda _=False: slot())

    def enterEvent(self, _):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.hasFocus()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        ink = QColor(T["ac" if hot else "fg"])
        half.sign(p, "sheet", QRectF(16, 16, 20, 20), ink)
        p.setFont(letters(14, 600))
        p.setPen(ink)
        p.drawText(QRectF(self.rect()).adjusted(48, 0, -44, 0), Qt.AlignVCenter, self.text())
        x, y = self.width() - 26.0, self.height() / 2
        p.setPen(QPen(ink, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x, y - 5), QPointF(x + 5, y), QPointF(x, y + 5)])


class TermsGate(QWidget):
    """Те же «Половины», что и на входе: слева условия, справа рой."""
    agreed = Signal()
    refused = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Условия использования")
        self.column = QWidget(self)
        box = stack(self.column)
        box.addStretch(1)
        self.title = Title("Пара слов о правилах")
        box.addWidget(self.title)
        box.addSpacing(18)
        self.links = []
        for key, title in DOCS:
            item = Paper(title, lambda key=key: self.read(key))
            box.addWidget(item)
            box.addSpacing(9)
            self.links.append(item)
        row = QHBoxLayout()
        row.setContentsMargins(1, 4, 0, 0)
        row.setSpacing(10)
        self.check = Check()
        words = label("Принимаю условия", "")
        words.setBuddy(self.check)
        row.addWidget(self.check)
        row.addWidget(words)
        row.addStretch()
        box.addLayout(row)
        box.addSpacing(12)
        self.go = Go("Продолжить", self.agreed.emit)
        self.go.setEnabled(False)
        self.check.toggled.connect(self.go.setEnabled)
        box.addWidget(self.go)
        box.addSpacing(12)
        note = label(POINT, "muted")
        note.setWordWrap(True)
        box.addWidget(note)
        box.addSpacing(6)
        self.no = face.link("Не принимаю, выйти", self.refused.emit)
        box.addWidget(self.no, 0, Qt.AlignLeft)
        box.addStretch(1)
        self.setStyleSheet(face.sheet())
        self.half, self.cloud = half.Half(), Cloud(600)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    def tick(self):
        self.cloud.sign = self.half.shape()
        self.cloud.advance("idle")
        self.update(half.panel(self.width(), self.height()))

    def showEvent(self, event):
        super().showEvent(event)
        self.clock.start()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        left, wide = half.column(self.width())
        self.column.setGeometry(left, 54, wide, self.height() - 68)

    def read(self, key):
        self.sheet = legal.LegalSheet(self, key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        half.ground(p, self.rect())
        half.head(p, half.column(self.width())[0], "Studio")
        self.half.paint(p, self.size(), self.devicePixelRatioF(), self.cloud)

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под условиями

    def mousePressEvent(self, event):
        if event.position().y() < 54:
            event.ignore()  # за верх окно по-прежнему перетаскивают
