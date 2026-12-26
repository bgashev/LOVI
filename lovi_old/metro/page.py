"""«Метроном»: большое окно инструмента."""
from PySide6.QtCore import QRect, Qt

from .. import stats
from ..studio import TOP, FullPage
from ..toolparts import painter
from ..voiceparts import header, place_header
from . import player as sound
from .orbit import OrbitView

SIDE = 22


class MetroPage(FullPage):
    key, title, empty = "metro", "Метроном", ""
    want, least = (1040, 792), (900, 700)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.player = sound.restore(box.host.settings)
        self.view = OrbitView()
        self.view.setParent(self)
        self.view.edited.connect(lambda: sound.remember(self.box.host.settings))
        self.view.toggled.connect(lambda on: stats.track("tool.metro") if on else None)
        self.view.setFocusPolicy(Qt.StrongFocus)
        self.arrange()

    def arrange(self):
        if not hasattr(self, "view"):
            return
        place_header(self, TOP, SIDE)
        self.view.setGeometry(QRect(SIDE, TOP + 56, self.width() - 2 * SIDE,
                                    self.height() - TOP - 76))

    def paintEvent(self, _):
        header(painter(self), self.title, self.status(), TOP, SIDE)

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
