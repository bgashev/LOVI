"""Окна внутри окна по эталону: затемнение, карточка по центру и кнопки на общей подложке."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from ..loader import card
from ..parts import font
from ..showcase import glass
from ..typeface import DISPLAY
from ..widgets import T, button, label

PILL = "min-height: 38px; max-height: 38px; border-radius: 19px; padding: 0 18px; font-size: 13px;"


def scrollbar():
    """Тонкая полоса прокрутки в цвет темы, без стрелок и дорожки."""
    thumb = QColor(T["mu"])
    soft = f"rgba({thumb.red()}, {thumb.green()}, {thumb.blue()}, 80)"
    return ("QScrollBar:vertical { background: transparent; border: none; width: 6px; margin: 4px 0; }"
            f"QScrollBar::handle:vertical {{ background: {soft}; border-radius: 3px; "
            "min-height: 36px; }"
            f"QScrollBar::handle:vertical:hover {{ background: {T['mu']}; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical "
            "{ height: 0; border: none; background: none; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }"
            "QScrollBar:horizontal { height: 0; }")


def pill(text, slot, kind="ghost"):
    item = button(text, kind, slot)
    if kind == "ghost":
        item.setStyleSheet(f"QPushButton {{ {PILL} background: transparent; border: none; "
                           f"color: {T['fg']}; font-weight: 700; }}"
                           f"QPushButton:hover {{ background: {T['soft']}; }}")
    else:
        item.setStyleSheet(PILL)
    # жирный шрифт из стиля шире того, по которому считается размер: подписи не обрезаем
    item.setMinimumWidth(QFontMetrics(font(13)).horizontalAdvance(text) + 40)
    return item


class Group(QWidget):
    """Общая подложка для текстовых кнопок."""

    def __init__(self, *items):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(11, 11, 11, 11)
        row.setSpacing(2)
        for item in items:
            row.addWidget(item)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        card(p, box, box.height() / 2)


class Face(QWidget):
    """Маленькая иллюстрация из матового стекла."""

    def __init__(self, key, side):
        super().__init__()
        self.key, self.hover = key, False
        self.setFixedSize(side, side)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), glass(self.key, "img", True, self.hover))


class Sheet(QDialog):
    """Диалог без системной рамки: накрывает своё окно, содержимое — в карточке self.body."""

    def __init__(self, parent, title, wide=460, mark="", note=""):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self.setModal(True)
        self.wide = wide
        self.card = QWidget(self)
        self.card.setObjectName("sheet")
        self.card.setStyleSheet(
            f"QCheckBox, QTreeWidget {{ color: {T['fg']}; }} "
            f"QTreeWidget, QLineEdit, QPlainTextEdit {{ background: {T['card']}; color: {T['fg']}; "
            f"border: none; border-radius: 14px; padding: 6px; outline: none; }} "
            f"QTreeWidget::item {{ height: 28px; }} "
            f"QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}"
            + scrollbar())
        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(20, 18, 20, 14)
        self.body.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        if mark:
            head.addWidget(Face(mark, 52))
        names = QVBoxLayout()
        names.setSpacing(2)
        self.title = label(title)
        self.title.setWordWrap(True)
        self.title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 17px; font-weight: 800;")
        names.addWidget(self.title)
        self.note = label(note, "muted")
        self.note.setWordWrap(True)
        self.note.setVisible(bool(note))
        names.addWidget(self.note)
        head.addLayout(names, 1)
        self.body.addLayout(head)

    def say(self, note):
        self.note.setText(note)
        self.note.setVisible(bool(note))

    def foot(self, left, *right):
        row = QHBoxLayout()
        row.addWidget(left)
        row.addStretch()
        row.addWidget(Group(*right))
        self.body.addLayout(row)

    def place(self):
        parent = self.parentWidget()
        if parent is None:
            self.resize(self.wide + 48, 640)
        else:
            owner = parent.window()
            self.setGeometry(owner.mapToGlobal(QPoint()).x(), owner.mapToGlobal(QPoint()).y(),
                             owner.width(), owner.height())
        wide = min(self.wide, self.width() - 24)
        self.card.setFixedWidth(wide)
        self.body.activate()
        want = max(self.body.sizeHint().height(), self.body.heightForWidth(wide))
        high = min(want, self.height() - 24)
        self.card.setGeometry((self.width() - wide) // 2, (self.height() - high) // 2, wide, high)

    def showEvent(self, event):
        self.place()
        super().showEvent(event)

    def resizeEvent(self, _):
        if self.isVisible():
            self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 14, 10, 110))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        box = QRectF(self.card.geometry())
        card(p, box, 26)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(box, 26, 26)


def ask(parent, title, note, choices, mark=""):
    """Вопрос с вариантами [(ключ, подпись)]; последний — главный. → ключ или None."""
    box = Sheet(parent, title, 440, mark, note)
    picked = []

    def take(key):
        picked.append(key)
        box.accept()

    items = [pill(text, lambda key=key: take(key), "go" if i == len(choices) - 1 else "ghost")
             for i, (key, text) in enumerate(choices)]
    box.foot(pill("Отмена", box.reject), *items)
    box.exec()
    return picked[0] if picked else None
