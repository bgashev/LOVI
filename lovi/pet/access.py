"""Mac: персонажу нужно разрешение спрашивать у Finder, где значки. Маленькая карточка говорит об этом по-человечески."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from ..hotkey import art
from ..studio import face
from ..widgets import T

WIDE, PAD, HIGH = 380, 22, 34              # HIGH — высота кнопок: по размеру надписи, не во всю карточку
SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_Automation"
WORDS = {
    "ask": ("Пустить персонажа к значкам?",
            "Чтобы лазать по папкам и файлам, ему нужно знать, где они лежат. macOS спросит, можно ли LOVI управлять Finder: согласись. Имена и содержимое файлов не читаются.",
            "Разрешить", "Не сейчас"),
    "denied": ("macOS не пускает к значкам",
               "Открой «Конфиденциальность и безопасность → Автоматизация» и включи у LOVI пункт Finder. Персонаж сам начнёт лазать по файлам.",
               "Открыть настройки", "Без значков"),
}


class Card(QWidget):
    """Отдельное окошко: персонаж живёт и без главного окна. Закрыли крестиком или Esc — ничего не меняем."""

    def __init__(self, kind, yes, no):
        super().__init__(None, Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.kind = kind
        self.title, self.text, agree, refuse = WORDS[kind]
        self.setWindowTitle(self.title)
        self.setAccessibleName(self.title + ". " + self.text)
        room = WIDE - 2 * PAD
        self.body = QFontMetricsF(face(13, 500)).boundingRect(QRectF(0, 0, room, 900), int(Qt.TextWordWrap), self.text).height()
        self.setFixedSize(WIDE, round(PAD + 34 + 14 + self.body + 20 + HIGH + PAD))
        self.yes = self.pill(agree, T["ac"], T["on"], yes)
        self.no = self.pill(refuse, T["soft"], T["fg"], no)
        right = WIDE - PAD
        for item in (self.yes, self.no):
            item.move(right - item.width(), self.height() - PAD - HIGH)
            right -= item.width() + 8

    def pill(self, words, back, ink, act):
        item = QPushButton(words, self)
        item.setCursor(Qt.PointingHandCursor)
        item.setFont(face(13, 700))
        item.setFixedSize(round(QFontMetricsF(face(13, 700)).horizontalAdvance(words)) + 36, HIGH)
        item.setStyleSheet(f"QPushButton {{ background: {back}; color: {ink}; border: none; border-radius: {HIGH // 2}px; font-size: 13px; font-weight: 700; }}"
                           f" QPushButton:hover {{ background: {QColor(back).lighter(110).name()}; }}")
        item.clicked.connect(lambda: (self.close(), act()))
        return item

    def open(self):
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.move(screen.availableGeometry().center() - self.rect().center())
        self.show()
        self.raise_()
        self.activateWindow()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        card = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1.3))
        p.drawRoundedRect(card, 22, 22)
        dot = QRectF(PAD, PAD, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawEllipse(dot)
        art.sign(p, "grid", dot.adjusted(8, 8, -8, -8), T["ac"], 2)
        p.setPen(QColor(T["fg"]))
        p.setFont(face(15, 800, True))
        p.drawText(QRectF(PAD + 46, PAD, WIDE - 2 * PAD - 46, 34), int(Qt.AlignLeft | Qt.AlignVCenter), self.title)
        p.setPen(QColor(T["mu"]))
        p.setFont(face(13, 500))
        p.drawText(QRectF(PAD, PAD + 48, WIDE - 2 * PAD, self.body + 2), int(Qt.AlignLeft | Qt.TextWordWrap), self.text)
