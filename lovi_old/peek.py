"""Загрузка из «Улова» на весь экран: та же «Сборка», что и в окне действий."""
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget

from . import engine
from .assemble import Scene
from .depth import IconButton
from .feed import cover


class Peek(QWidget):
    def __init__(self, window, task):
        super().__init__(window)
        self.window_, self.task = window, task
        self.setGeometry(window.rect())
        self.show()  # до «Сборки»: она снимает кадр под собой и не должна попасть в него сама
        items = []
        if task.playlist:
            titles = {v["n"]: v.get("title", "") for v in task.playlist["videos"]}
            items = [(n, titles[n], lambda n=n: task.rows_art.get(n, QPixmap()))
                     for n in task.items if n in titles]
        art = task.art if not task.art.isNull() else cover(task)
        self.scene = Scene(self, task, SimpleNamespace(pix=art), engine.platform_of(task.url), items)
        self.scene.under.fill(Qt.transparent)  # под сценой нет окна выбора: таять нечему
        self.scene.destroyed.connect(self.done)
        self.back = IconButton("back", "Назад в «Улов»")
        self.back.setParent(self)
        self.back.clicked.connect(lambda: window.close_peek(self))
        self.back.move(24, 24)
        self.back.show()
        self.back.raise_()
        self.setFocus()

    def done(self):
        self.window_.close_peek(self)

    def sync(self):
        if self.scene.leaving is not None:
            return
        if self.task.status == "done":
            self.scene.finish()
        elif self.task.status != "run":
            self.scene.drop()

    def mousePressEvent(self, event):
        event.accept()  # клики не должны попадать на главный экран под нами
