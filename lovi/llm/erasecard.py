"""«Стереть объект» прямо в разговоре: фото в карточке, кисть по лишнему и кнопка."""
import os
import tempfile

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import toolwork
from ..eraser import SIZES, MaskView
from ..neural import inpaint
from ..widgets import T, button

WIDE, HIGH = 430, 360


class Brush(MaskView):
    def wheelEvent(self, event):  # колесо листает разговор, а фото приближает только с Ctrl
        if event.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(event)
        event.ignore()


class EraseCard(QWidget):
    """chosen отдаёт путь к маске (белое — стереть)."""
    chosen = Signal(str)

    def __init__(self, files):
        super().__init__()
        self.setObjectName("erasecard")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(f"#erasecard {{ background: {T['card']}; border: 1px solid {T['line']};"
                           " border-radius: 26px; }")
        self.setFixedWidth(WIDE)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        self.title = QLabel("Закрась лишнее кистью")
        self.title.setStyleSheet(f"color: {T['fg']}; font-weight: 700; font-size: 15px;")
        box.addWidget(self.title)
        self.view = Brush(self)
        box.addWidget(self.view)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.smaller = button("−", "chip", lambda: self.resize_brush(-1))
        self.bigger = button("+", "chip", lambda: self.resize_brush(1))
        self.undo = button("↺", "chip", self.view.undo_stroke)
        self.smaller.setToolTip("Кисть тоньше")
        self.bigger.setToolTip("Кисть толще")
        self.undo.setToolTip("Убрать последний мазок")
        self.go = button("Стереть", "go", self.run)
        for item in (self.smaller, self.bigger, self.undo):
            row.addWidget(item)
        row.addStretch()
        row.addWidget(self.go)
        box.addLayout(row)
        try:
            picture = toolwork.load_picture(files[0])[0]
        except Exception:
            self.title.setText("Не открылось фото: " + os.path.basename(files[0]))
            self.view.hide()
            self.go.setEnabled(False)
            return
        self.size_of = picture.size
        high = min(HIGH, max(180, round((WIDE - 28) * picture.height / picture.width)))
        self.view.setFixedSize(WIDE - 28, high)
        self.view.open(picture.convert("RGB"))
        self.view.brush = SIZES[3]
        self.view.painted.connect(self.sync)
        if not inpaint.ready():
            self.title.setText("Закрась лишнее. Разово скачаю 88 МБ")
        self.sync()

    def sync(self):
        self.go.setEnabled(self.view.selected())

    def resize_brush(self, step):
        at = SIZES.index(self.view.brush) + step
        self.view.brush = SIZES[max(0, min(len(SIZES) - 1, at))]
        self.view.update()

    def run(self):
        if not self.view.selected():
            return
        handle, path = tempfile.mkstemp(prefix="lovi-mask-", suffix=".png")
        os.close(handle)
        self.view.selection(self.size_of).save(path)
        self.setEnabled(False)
        self.chosen.emit(path)
