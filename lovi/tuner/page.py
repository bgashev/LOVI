"""«Тюнер»: большое окно инструмента."""
from .. import stats
from ..studio import FullPage
from . import view as tuner


class TunerPage(FullPage):
    key, title, empty = "tuner", "Тюнер", ""
    want, least = (1040, 720), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        tuner.restore(box.host.settings)
        self.view = tuner.TunerView(False)
        self.view.setParent(self)
        self.view.edited.connect(lambda: tuner.remember(self.box.host.settings))

    def layout_page(self, area):
        self.view.setGeometry(area)

    def status(self):
        return "Нажми на струну, чтобы услышать эталон · A4 меняется внизу справа"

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
