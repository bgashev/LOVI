"""QWERTY: слова, набранные не на том языке, чинятся сами. Раньше жил вкладкой в HotKey, движок у них общий."""
from ..studio import TOP, FullPage
from ..toolparts import painter
from ..voiceparts import header, place_header
from . import service
from .fixpage import FixPage

SIDE = 22


class QwertyPage(FullPage):
    key, title, empty = "qwerty", "QWERTY", ""
    want, least = (1160, 760), (960, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.service = service.shared(box.host)
        self.fix = FixPage(self.service, self)
        self.service.changed.connect(self.update)
        self.arrange()

    def arrange(self):
        if not hasattr(self, "fix"):
            return
        place_header(self, TOP, SIDE)
        self.fix.setGeometry(SIDE, TOP + 58, self.width() - 2 * SIDE, self.height() - TOP - 58 - SIDE)

    def retheme(self):
        super().retheme()
        self.fix.dress()

    def status(self):
        return "Слова под присмотром" if self.service.guarding else "Чинит слова, набранные не на том языке"

    def paintEvent(self, _):
        header(painter(self), self.title, self.status(), TOP, SIDE, self.width() - 2 * SIDE - 70)
