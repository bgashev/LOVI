"""Что отправить из LOVI: сетка инструментов поверх переписки."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QScrollArea, QWidget

from ..home import draw_thing
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import Round, icon, square

CELL_W, CELL_H, COLS = 102, 100, 5


def tools():
    """[(ключ, имя, подпись)] — то, что есть на этом компьютере и что имеет смысл переслать."""
    from .. import toolbox
    skip = set(toolbox.HIDDEN) | set(toolbox.INSIDE_PHOTO) | set(toolbox.SOON) | {"chat"}
    return [(key, title, note) for key, title, note, _ in toolbox.TOOLS if key not in skip]


def about(key):
    """(имя, подпись, есть ли здесь) или None, если о таком инструменте эта версия не знает."""
    from .. import toolbox
    for found, title, note, _ in toolbox.TOOLS:
        if found == key:
            return title, note, key not in toolbox.HIDDEN
    return None


class Grid(QWidget):
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.items, self.over = tools(), None
        self.setMouseTracking(True)
        rows = (len(self.items) + COLS - 1) // COLS
        self.setFixedSize(COLS * CELL_W, rows * CELL_H)

    def cell(self, i):
        return QRectF(i % COLS * CELL_W + 3, i // COLS * CELL_H + 3, CELL_W - 6, CELL_H - 6)

    def at(self, point):
        return next((i for i in range(len(self.items)) if self.cell(i).contains(point)), None)

    def paintEvent(self, event):
        p = painter(self)
        for i, (key, title, _) in enumerate(self.items):
            box = self.cell(i)
            if not box.intersects(QRectF(event.rect())):
                continue
            lift = 3 if i == self.over else 0
            if lift:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(box, 16, 16)
            draw_thing(p, key, QRectF(box.center().x() - 22, box.y() + 7 - lift, 44, 44))
            p.setFont(face(11, 600))
            p.setPen(QColor(T["fg"]))        # длинное имя в две строки, без «…»
            p.drawText(QRectF(box.x() + 2, box.y() + 55, box.width() - 4, 36), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, title)

    def mouseMoveEvent(self, event):
        found = self.at(event.position())
        if found != self.over:
            self.over = found
            self.setCursor(Qt.ArrowCursor if found is None else Qt.PointingHandCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        found = self.at(event.position())
        if found is not None and event.button() == Qt.LeftButton:
            self.picked.emit(self.items[found][0])


class Picker(QWidget):
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.grid = Grid()
        self.grid.picked.connect(self.choose)
        self.area = QScrollArea(self)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setWidget(self.grid)
        self.area.viewport().setAutoFillBackground(False)
        self.grid.setAutoFillBackground(False)
        self.close_btn = Round(self, "x", "Закрыть", self.hide, 30)
        self.hide()

    def present(self):
        self.area.setStyleSheet("QScrollArea { background: transparent; } QScrollBar:vertical { width: 5px; background: transparent; }"
                                f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 2px; min-height: 30px; }}"
                                "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")
        self.grid.setStyleSheet("background: transparent;")
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        self.show()
        self.raise_()
        self.setFocus()

    def card(self):
        wide, high = COLS * CELL_W + 28, min(440, self.height() - 60)
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def arrange(self):
        card = self.card()
        self.area.setGeometry(int(card.x()) + 14, int(card.y()) + 52, COLS * CELL_W + 8, int(card.height()) - 64)
        self.close_btn.move(int(card.right()) - 42, int(card.y()) + 12)

    def resizeEvent(self, _):
        self.arrange()

    def choose(self, key):
        self.hide()
        self.picked.emit(key)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.hide()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self.card().contains(event.position()):
            self.hide()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 160))
        card = self.card()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 24, 24)
        icon(p, "grid", square(card.x() + 30, card.y() + 27, 18), T["ac"])
        text(p, QRectF(card.x() + 48, card.y() + 16, card.width() - 108, 22), "Отправить инструмент", 15, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
