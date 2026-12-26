"""Analyzer: разделы слева, справа выбранный. «Память» живёт здесь целиком, поэтому страница растёт из неё."""
import sys

from PySide6.QtCore import QRectF

from ..disk.page import DiskPage
from ..studio import SIDE, TOP, text
from ..toolparts import painter
from ..voiceparts import header
from ..widgets import T
from .view import GROUPS, NAV, Building, Nav, Startup

GAP = 14


class AnalyzerPage(DiskPage):
    title = "Analyzer"
    want, least = (1240, 780), (1060, 660)
    section = "startup"
    tab_cell = 80          # колонка разделов заняла место: вкладки «Памяти» чуть уже

    def __init__(self, box):
        super().__init__(box)
        self.nav = Nav(self)
        self.nav.picked.connect(self.go)
        self.startup = Startup(self, box.host)
        self.startup.changed.connect(self.update)
        self.building = Building(self)
        if not self.on_windows():          # на Mac «Автозагрузка» ещё строится: сразу то, что работает
            self.section = self.nav.current = "disk"
        self.sync_sections()

    # --- раскладка --------------------------------------------------------------------
    def body(self):
        return super().body().adjusted(NAV + GAP, 0, 0, 0)

    def layout_page(self, area):
        super().layout_page(area)
        if not hasattr(self, "nav"):
            return
        self.nav.setGeometry(SIDE, area.y(), NAV, area.height())
        self.startup.setGeometry(area)
        self.building.setGeometry(area)

    # --- разделы ----------------------------------------------------------------------
    def go(self, key):
        self.section = key
        if key in ("startup", "disk") and self.nav.current != key:
            self.nav.current = key
        self.sync_sections()
        self.arrange()

    def on_windows(self):
        return sys.platform == "win32"

    def sync_sections(self):
        if not hasattr(self, "nav"):
            return
        listing = self.section == "startup" and self.on_windows()
        self.startup.setVisible(listing)
        self.building.setVisible(self.section != "disk" and not listing)
        if self.building.isVisibleTo(self):
            glyph = next((g for _, inside in GROUPS for name, g in inside if name == self.section), "power")
            self.building.show_for(glyph)
        if listing and not self.startup.asked:
            self.startup.load()
        self.reveal_view(self.stack.currentIndex() == 2)
        self.nav.update()
        self.update()

    def reveal_view(self, on):
        """Всё своё «Память» показывает только в своём разделе, даже если подсчёт закончился за его пределами."""
        disk = self.section == "disk"
        super().reveal_view(on and disk)
        if not disk:
            self.stack.hide()

    def viewing(self):
        return self.section == "disk" and super().viewing()

    def escape(self):
        return self.section == "disk" and super().escape()

    def add(self, paths):
        self.go("disk")
        super().add(paths)

    def show_path(self, path):
        self.go("disk")
        super().show_path(path)

    def arrange(self):
        super().arrange()
        if hasattr(self, "head_cap"):
            self.head_cap.setVisible(self.viewing())

    def refresh(self):
        super().refresh()
        if self.section == "startup" and self.on_windows() and self.startup.asked:
            self.startup.load()      # пока нас не было, что-то могло добавиться

    def retheme(self):
        super().retheme()
        if hasattr(self, "startup"):
            self.startup.paint_style()

    def status(self):
        if self.section == "disk":
            return super().status()
        if self.section == "startup" and self.on_windows():
            return self.startup.status()
        return "В разработке"

    def paintEvent(self, event):
        if self.section == "disk":
            return super().paintEvent(event)
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE)
        if self.building.isVisibleTo(self):
            area = self.body()
            top = area.y() + min(area.height() * .42, 250) + 118
            name = "Автозагрузка на Mac" if self.section == "startup" else self.section
            text(p, QRectF(area.x(), top, area.width(), 26), name, 18, None, 800, True)
            text(p, QRectF(area.x(), top + 30, area.width(), 18), "Строим этот раздел", 12, T["mu"], 600)
