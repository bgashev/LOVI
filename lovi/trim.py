"""«Фрагмент»: скачать не весь ролик, а кусок между двумя отметками.

Включается ножницами в капсуле действий: времена «с» и «по» и дорожка с ручками.
Времена можно вписать руками (130, 2:10, 1:02:03) или подвинуть ручки."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .converter import Range
from .playlist import clock
from .widgets import T, Segmented

LEAST = 1        # секунда: короче вырезать нечего
START = 60       # сколько отмерено, пока ничего не двигали


def read_time(text):
    """Секунды из «90», «1:30» или «1:02:03»; None, если это не время."""
    parts = text.strip().replace(".", ":").replace(",", ":").split(":")
    if not 1 <= len(parts) <= 3 or not all(p.isdecimal() and len(p) < 7 for p in parts):
        return None
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return total


class Track(Range):
    """Те же две ручки, что у GIF в конвертере, но во всю ширину и по целым секундам."""
    moved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("Границы фрагмента")
        self.setFixedHeight(22)

    def track(self):
        return max(self.width(), 60)

    def move_end(self, end, value):
        value = round(value)
        if end == "a":
            self.a = float(min(max(value, 0), self.b - LEAST))
        else:
            self.b = float(max(min(value, int(self.length)), self.a + LEAST))
        self.update()
        self.moved.emit()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return QWidget.keyPressEvent(self, event)
        end = "a" if event.modifiers() & Qt.ShiftModifier else "b"
        self.move_end(end, getattr(self, end) + step)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        middle = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(0, middle - 3, self.width(), 6), 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(self.x(self.a), middle - 3, self.x(self.b) - self.x(self.a), 6))
        for value in (self.a, self.b):
            p.drawEllipse(QPointF(self.x(value), middle), 9, 9)


class Trim(QWidget):
    changed = Signal()
    HIGH = 34

    def __init__(self, length):
        super().__init__()
        self.length = int(length)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        self.choice = Segmented([("all", "Весь ролик"), ("cut", "Фрагмент")], "all", 108, 30, True)
        self.choice.changed.connect(self.switched)
        self.choice.setParent(self)
        self.choice.hide()  # включают ножницы в капсуле действий
        self.row = QWidget()
        self.row.setMaximumWidth(430)
        line = QHBoxLayout(self.row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        self.fields = []
        for name in ("Начало фрагмента", "Конец фрагмента"):
            field = QLineEdit()
            field.setObjectName("time")
            field.setAccessibleName(name)
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(70, 34)
            field.editingFinished.connect(self.typed)
            self.fields.append(field)
        self.track = Track()
        self.track.length = float(max(self.length, LEAST))
        self.track.a, self.track.b = 0.0, float(min(START, self.length))
        self.track.moved.connect(self.show_times)
        line.addWidget(self.fields[0])
        line.addWidget(self.track, 1)
        line.addWidget(self.fields[1])
        holder = QHBoxLayout()
        holder.addStretch()
        holder.addWidget(self.row, 20)
        holder.addStretch()
        box.addLayout(holder)
        self.row.hide()
        self.setFixedHeight(self.HIGH)
        self.show_times(quiet=True)

    def switched(self, key):
        self.row.setVisible(key == "cut")
        self.changed.emit()

    def on(self):
        return self.choice.key() == "cut"

    def cut(self):
        """[начало, конец] в секундах или None, когда нужен весь ролик."""
        a, b = int(self.track.a), int(self.track.b)
        if self.choice.key() != "cut" or (a <= 0 and b >= self.length):
            return None
        return [a, b]

    def share(self):
        cut = self.cut()
        return (cut[1] - cut[0]) / self.length if cut else 1.0

    def typed(self):
        a, b = (read_time(field.text()) for field in self.fields)
        track = self.track
        a = int(track.a) if a is None else min(a, self.length - LEAST)
        b = int(track.b) if b is None else min(b, self.length)
        if b <= a:  # начало перенесли за конец: сохраняем прежнюю длину куска
            b = min(a + max(int(track.b - track.a), LEAST), self.length)
        changed = (a, b) != (int(track.a), int(track.b))
        track.a, track.b = float(a), float(b)
        track.update()
        self.show_times(quiet=not changed)

    def show_times(self, quiet=False):
        for field, value in zip(self.fields, (self.track.a, self.track.b)):
            field.setText(clock(value))
        if not quiet:
            self.changed.emit()
