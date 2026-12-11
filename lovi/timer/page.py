"""LOVI Timer: большое окно инструмента."""
from PySide6.QtCore import QRect, Qt

from ..studio import TOP, FullPage
from ..toolparts import painter
from ..voiceparts import header, place_header
from . import engine as eng
from .dial import TimerView

SIDE = 22


class TimerPage(FullPage):
    key, title, empty = "timer", "LOVI Timer", ""
    want, least = (1040, 728), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.timer = eng.shared(box.host)
        self.view = TimerView(box.host)
        self.view.setParent(self)
        self.view.edited.connect(lambda: eng.remember(self.box.host.settings))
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
        t = self.timer
        if t.running:
            return "Таймер идёт и когда окно закрыто · за минуту до конца напомню"
        return "Выключить, сон или перезагрузка по таймеру · «Не спать»"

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
        return self.timer.running or self.timer.awake

    def shutdown(self):
        pass   # таймер идёт и когда окно закрыли: его отменяет человек
