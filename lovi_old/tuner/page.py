"""«Тюнер»: большое окно инструмента."""
from PySide6.QtCore import QRect

from .. import stats
from ..studio import TOP, FullPage
from ..toolparts import painter
from ..voiceparts import header, place_header
from . import view as tuner
from .orbit import OrbitTuner

SIDE = 22


class TunerPage(FullPage):
    key, title, empty = "tuner", "Тюнер", ""
    want, least = (1040, 792), (900, 700)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        tuner.restore(box.host.settings)
        self.view = OrbitTuner()
        self.view.setParent(self)
        self.view.edited.connect(lambda: tuner.remember(self.box.host.settings))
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
        return "Нажми на струну, чтобы услышать эталон"

    def refresh(self):
        super().refresh()
        stats.track("tool.tuner")
        self.view.setFocus()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass
