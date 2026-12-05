"""«Стереть объект» прямо в разговоре: фото в карточке, кисть по лишнему и кнопка."""
import os
import tempfile
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import toolwork
from ..eraser import SIZES, MaskView
from ..neural import findobject, inpaint
from ..widgets import T
from . import lens

WIDE, HIGH = 430, 360


class Brush(MaskView):
    """Кисть поверх найденного нейросетью: её пятно лежит снизу и переживает отмену мазков."""
    base = None

    def put(self, found):
        """found — PIL L (белое — найдено)."""
        w, h = self.mask.width(), self.mask.height()
        small = found.resize((w, h))
        alpha = QImage(small.tobytes(), w, h, w, QImage.Format_Alpha8)
        self.base = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        self.base.fill(QColor(255, 40, 40))
        p = QPainter(self.base)
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.drawImage(0, 0, alpha)
        p.end()
        self.redraw()

    def redraw(self):
        self.mask.fill(0)
        if self.base is not None:
            p = QPainter(self.mask)
            p.drawImage(0, 0, self.base)
            p.end()
        for stroke in self.strokes:
            self.ink(*stroke)
        self.painted.emit()
        self.update()

    def undo_stroke(self):
        if self.strokes:
            self.strokes.pop()
        elif self.base is not None:
            self.base = None
        else:
            return False
        self.redraw()
        return True

    def selected(self):
        return self.base is not None or super().selected()

    def wheelEvent(self, event):  # колесо листает разговор, а фото приближает только с Ctrl
        if event.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(event)
        event.ignore()


class EraseCard(QWidget):
    """chosen отдаёт путь к маске (белое — стереть)."""
    chosen = Signal(str)
    looked = Signal(object, str)   # (маска или None, что пошло не так)
    saying = Signal(str)

    def __init__(self, files, what=""):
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
        self.smaller = lens.Round("minus", "Кисть тоньше", lambda: self.resize_brush(-1), 30, "glass")
        self.bigger = lens.Round("plus", "Кисть толще", lambda: self.resize_brush(1), 30, "glass")
        self.undo = lens.Round("undo", "Убрать последний мазок", self.view.undo_stroke, 30,
                               "glass")
        self.smaller.setToolTip("Кисть тоньше")
        self.bigger.setToolTip("Кисть толще")
        self.undo.setToolTip("Убрать последний мазок")
        self.go = lens.Capsule("Стереть", self.run, "ink", "rubber")
        self.wipe = lens.Capsule("Резинка", self.toggle_rubber)
        self.wipe.setToolTip("Убрать лишнее из красного")
        self.wipe.setCheckable(True)
        for item in (self.smaller, self.bigger, self.undo, self.wipe):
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
        if what:
            self.look(picture, what)

    def look(self, picture, what):
        words = findobject.english(what)
        if not words:
            self.title.setText(f"Не знаю, что такое «{what[:18]}»: закрась кистью")
            return
        self.looked.connect(self.found)
        self.saying.connect(self.title.setText)
        self.what = what[:18]
        size = 0 if findobject.ready() else 140
        size += 0 if inpaint.ready() else 88
        self.title.setText(f"Ищу «{self.what}»" + (f". Разово скачаю {size} МБ" if size else "…"))
        picture = picture.convert("RGB")

        def work():
            try:
                findobject.prepare()
                result, problem = findobject.find(picture, words), ""
            except Exception as error:
                result, problem = None, str(error) or "поиск не вышел"
            try:
                self.looked.emit(result, problem)
            except RuntimeError:  # карточку уже убрали из разговора
                pass

        threading.Thread(target=work, daemon=True).start()

    def found(self, mask, problem):
        if problem:
            self.title.setText("Поиск не вышел: закрась кистью")
            self.title.setToolTip(problem)
        elif mask is None:
            self.title.setText(f"Не нашёл «{self.what}»: закрась кистью")
        else:
            self.view.put(mask)
            self.title.setText(f"Нашёл «{self.what}»? Проверь красное")

    def toggle_rubber(self):
        self.view.rubber = self.wipe.isChecked()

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
