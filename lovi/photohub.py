"""«LOVI Photo»: всё про одну картинку в одном месте — правки, увеличить, убрать фон. Это тонкая оболочка: каждый режим — готовая страница, а сверху общий переключатель."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from . import toolbox
from .toolbox import SWITCH_CELL, SWITCH_COUNT, TOP
from .voiceparts import Segments

assert SWITCH_COUNT == 3
MODES = (("photo", "Редактор"), ("upscale", "Увеличить"), ("cutout", "Убрать фон"))
TITLE = "LOVI Photo"


class PhotoHub(QWidget):
    key, title, empty = "lphoto", TITLE, "Брось сюда фото"
    full = True
    want, least = (1100, 760), (940, 640)   # уже — переключатель режимов цепляет колонку настроек

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.kids, self.mode, self.files = {}, MODES[0][0], []
        self.seg = Segments(MODES, self.mode, SWITCH_CELL, 40, True)
        self.seg.setParent(self)
        for item in (self.seg, *self.seg.buttons):   # без коралловой рамки фокуса вокруг режима
            item.setFocusPolicy(Qt.NoFocus)
        self.seg.changed.connect(self.pick)
        self.hide()

    # --- режимы ---
    def kid(self, key):
        if key not in self.kids:
            cls = toolbox.PAGES.get(key) or toolbox.full_page(key)
            page = cls(self.box)
            page.setParent(self)
            page.title = TITLE
            page.in_hub = True   # шапка уступает место переключателю
            page.setGeometry(self.rect())
            page.hide()
            self.kids[key] = page
        return self.kids[key]

    def active(self):
        return self.kid(self.mode)

    def pick(self, key):
        if key == self.mode:
            return
        if any(page.work.running for page in self.kids.values()):
            self.seg.select(self.mode)
            self.box.say("Дождись конца работы")
            return
        self.active().hide()
        self.mode = key
        page = self.active()
        page.setGeometry(self.rect())
        page.show()
        page.refresh()
        if self.files and not page.loaded():
            page.add(self.files)
        self.seg.raise_()
        page.setFocus()

    def open_mode(self, key):
        """Открыть сразу нужный режим (из других мест программы)."""
        if key in dict(MODES) and key != self.mode:
            self.seg.select(key)
            self.pick(key)

    # --- то, что требует витрина от страницы ---
    def add(self, paths):
        self.files = list(paths)
        self.active().add(paths)

    def refresh(self):
        page = self.active()
        page.setGeometry(self.rect())
        page.show()
        page.refresh()
        self.arrange()

    def setFocus(self, *args):
        self.active().setFocus(*args)

    def retheme(self):
        for page in self.kids.values():
            if hasattr(page, "retheme"):
                page.retheme()
        self.seg.update()

    def shutdown(self):
        for page in self.kids.values():
            if hasattr(page, "shutdown"):
                page.shutdown()

    def __getattr__(self, name):
        """Всё остальное (work, loaded, escape…) спрашивают у открытого режима."""
        if name.startswith("__") or name in ("kids", "mode"):
            raise AttributeError(name)
        return getattr(self.active(), name)

    def arrange(self):
        self.seg.move((self.width() - self.seg.width()) // 2, TOP)
        self.seg.raise_()

    def resizeEvent(self, event):
        for page in self.kids.values():
            page.setGeometry(self.rect())
        self.arrange()
        super().resizeEvent(event)
