"""Заготовки команд: набрал «/» в поле — выбрал из списка, текст встал в поле."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from .. import store as appstore
from ..parts import font
from ..widgets import T
from . import lens

FILE = "llm_commands.json"
MOST = 20
BUILT = (
    ("перескажи", "Коротко перескажи главное по пунктам:\n"),
    ("исправь", "Исправь ошибки и опечатки, смысл и стиль не меняй. Покажи только готовый текст:\n"),
    ("переведи", "Переведи на английский:\n"),
    ("казахский", "Переведи на казахский:\n"),
    ("реклама", "Напиши радиоролик на 30 секунд. Что рекламируем: "),
    ("сценарий", "Напиши сценарий вертикального ролика на 20 секунд по секундам. Тема: "),
    ("пост", "Напиши пост для соцсетей: живо, без штампов, с призывом в конце. Тема: "),
    ("письмо", "Составь вежливый деловой ответ на это письмо:\n"),
    ("3d", "/3d "),
    ("тюнер", "Включи тюнер, настрой гитару"),
    ("метроном", "Включи метроном на 100, 4/4"),
    ("темп", "Определи темп этой песни и включи метроном: "),
    ("цвет", "Сделай теплее, ярче и подними тени"),
    ("кино", "Наложи фильтр как в кино"),
    ("сожми", "Сожми до 1 МБ"),
    ("фон", "Убери фон"),
    ("заливка", "Убери лишнее на фото"),
    ("идеи", "Дай 10 непохожих друг на друга идей. Задача: "),
    ("объясни", "Объясни простыми словами, с одним примером: "),
)
ADD, DROP = "своя", "убрать"
ROW, SHOWN = 36, 7


def mine():
    """Свои заготовки: [(имя, текст)]."""
    data = appstore._read(FILE, [])
    return [(str(x[0]), str(x[1])) for x in data
            if isinstance(x, list) and len(x) == 2] if isinstance(data, list) else []


def save(name, text):
    name = "".join(name.lower().lstrip("/").split())[:24]
    if not name or not text.strip() or name in (ADD, DROP) or name in dict(BUILT):
        raise ValueError("нужно своё имя без «/» и текст заготовки")
    own = mine()
    at = next((i for i, x in enumerate(own) if x[0] == name), None)
    if at is None:
        if len(own) >= MOST:
            raise ValueError(f"своих заготовок не больше {MOST}")
        own.append((name, text[:2000]))
    else:
        own[at] = (name, text[:2000])  # правка не меняет порядок
    appstore._write(FILE, own)
    return name


def remove(name):
    appstore._write(FILE, [x for x in mine() if x[0] != name])


def matches(typed):
    """Что показать на набранное в поле. Пусто — меню не нужно."""
    if not typed.startswith("/") or any(c.isspace() for c in typed):
        return []
    start = typed[1:].lower()
    own = mine()
    every = [*own, *BUILT, (ADD, "Добавить свою заготовку")]
    if own:
        every.append((DROP, "Убрать свою заготовку"))
    return [x for x in every if x[0].startswith(start)]


class Menu(lens.Glass):
    chosen = Signal(str, str)

    def __init__(self, parent):
        super().__init__(18, parent)
        self.solid = True
        self.items, self.at = [], 0
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def show_for(self, typed):
        items = matches(typed)
        if items != self.items:
            self.at = 0
        self.items = items
        self.setVisible(bool(items))
        if items:
            self.setFixedHeight(min(len(items), SHOWN) * ROW + 12)
            self.update()

    def top(self):
        return max(0, min(self.at - SHOWN + 1, len(self.items) - SHOWN))

    def key(self, key):
        """Стрелки, Enter, Tab и Esc, пока меню открыто. True — клавиша наша."""
        if not self.items or self.isHidden():
            return False
        if key in (Qt.Key_Up, Qt.Key_Down):
            self.at = (self.at + (1 if key == Qt.Key_Down else -1)) % len(self.items)
            self.update()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self.pick(self.at)
        elif key == Qt.Key_Escape:
            self.hide()
        else:
            return False
        return True

    def pick(self, index):
        name, text = self.items[index]
        self.hide()
        self.chosen.emit(name, text)

    def row_at(self, y):
        row = int((y - 6) // ROW) + self.top()
        return row if 0 <= row < len(self.items) else None

    def mouseMoveEvent(self, event):
        row = self.row_at(event.position().y())
        if row is not None and row != self.at:
            self.at = row
            self.update()

    def mousePressEvent(self, event):
        row = self.row_at(event.position().y())
        if row is not None:
            self.pick(row)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))  # под списком ничего не должно просвечивать
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 16, 16)
        first = self.top()
        for number, (name, text) in enumerate(self.items[first:first + SHOWN]):
            box = QRectF(6, 6 + number * ROW, self.width() - 12, ROW - 2)
            chosen = number + first == self.at
            if chosen:  # «Чернила»: тёмная капсула, текст наоборот
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["fg"]))
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            p.setPen(QColor(T["bg" if chosen else "fg"]))
            p.setFont(font(12, 700))
            p.drawText(box.adjusted(14, 0, 0, 0), Qt.AlignVCenter, "/" + name)
            p.setFont(font(11, 400))
            p.setPen(QColor(T["bg" if chosen else "mu"]))
            rest = box.adjusted(130, 0, -14, 0)
            line = QFontMetrics(p.font()).elidedText(" ".join(text.split()), Qt.ElideRight,
                                                     int(rest.width()))
            p.drawText(rest, Qt.AlignVCenter, line)
        p.end()
