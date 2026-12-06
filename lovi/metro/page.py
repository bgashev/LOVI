"""«Метроном»: большое окно инструмента."""
from PySide6.QtCore import Qt

from .. import stats
from ..studio import FullPage
from . import player as sound
from .view import MetroView


class MetroPage(FullPage):
    key, title, empty = "metro", "Метроном", ""
    want, least = (1040, 720), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.player = sound.restore(box.host.settings)
        self.view = MetroView(False)
        self.view.setParent(self)
        self.view.edited.connect(lambda: sound.remember(self.box.host.settings))
        self.view.toggled.connect(lambda on: stats.track("tool.metro") if on else None)
        self.view.setFocusPolicy(Qt.StrongFocus)

    def layout_page(self, area):
        self.view.setGeometry(area)

    def status(self):
        return "Пробел — старт и стоп · колесо мыши и стрелки — темп · T — тап"

    def refresh(self):
        super().refresh()
        self.view.setFocus()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return self.player.on

    def shutdown(self):
        pass   # метроном играет и когда окно закрыли: его останавливает человек
