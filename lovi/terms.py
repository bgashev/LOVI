"""Первый запуск: оферта, конфиденциальность и правила. Пока не приняты, программа
закрыта этим экраном, а статистика не отправляется."""
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import clip
from .brand import NAME
from .widgets import T, button, label, window_shape

VERSION = "2026-11-29"  # редакция документов на сайте; сменится — спросим заново
SITE = "https://lovi.voob.kz/"
DOCS = (("offer", "Публичная оферта"), ("privacy", "Конфиденциальность"),
        ("rules", "Правила"))
POINTS = ("Скачивай и обрабатывай только то, на что у тебя есть права.",
          "Файлы обрабатываются на твоём компьютере и не загружаются на наши серверы.",
          "Анонимная статистика включена. Выключить: Настройки → «Свежесть».")


def accepted(settings):
    return settings.get("terms") == VERSION


class TermsGate(QWidget):
    agreed = Signal()
    refused = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Условия использования")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 56, 20, 24)
        column = QWidget()
        column.setFixedWidth(470)
        box = QVBoxLayout(column)
        box.setContentsMargins(20, 0, 20, 0)
        box.setSpacing(12)
        box.addStretch()
        head = label("Пара слов перед стартом", "huge")
        head.setStyleSheet("font-size: 22px")
        box.addWidget(head, 0, Qt.AlignHCenter)
        for text in POINTS:
            line = label("•  " + text, "note")
            line.setWordWrap(True)
            box.addWidget(line)
        links = QHBoxLayout()
        links.setSpacing(8)
        self.links = []
        for key, title in DOCS:
            item = button(title, "soft", lambda key=key: self.read(key))
            item.setToolTip(f"Открыть на сайте: {SITE}{key}/")
            links.addWidget(item)
            self.links.append(item)
        box.addSpacing(4)
        box.addLayout(links)
        self.check = clip.Toggle("Принимаю условия",
                                 "Оферта, конфиденциальность и правила", False)
        box.addWidget(self.check, 0, Qt.AlignHCenter)
        self.go = button(f"Начать пользоваться {NAME}", "go", self.agreed.emit)
        self.go.setEnabled(False)
        self.check.toggled.connect(self.go.setEnabled)
        box.addWidget(self.go)
        self.no = button("Не принимаю, выйти", "soft", self.refused.emit)
        box.addWidget(self.no, 0, Qt.AlignHCenter)
        box.addStretch()
        outer.addStretch()
        outer.addWidget(column)
        outer.addStretch()

    def read(self, key):
        QDesktopServices.openUrl(QUrl(f"{SITE}{key}/?lang=ru"))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(T["bg"]))

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под условиями

    def mousePressEvent(self, event):
        if event.position().y() < 54:
            event.ignore()  # за верх окно по-прежнему перетаскивают
