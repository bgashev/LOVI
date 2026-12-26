"""«Photo»: всё про одну картинку в одном месте — правки, увеличить, убрать фон. Это тонкая оболочка: каждый режим — готовая страница, а сверху общий переключатель.

Фото на все режимы одно: правки, снятый фон и увеличенная копия едут дальше сами."""
import os
import shutil
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from . import photo, toolbox
from .toolbox import ORIGIN, SWITCH_CELL, SWITCH_COUNT, TOP, Work
from .voiceparts import Marked

assert SWITCH_COUNT == 3
MODES = (("photo", "Редактор"), ("upscale", "Увеличить"), ("cutout", "Убрать фон"))
TITLE = "Photo"


class PhotoHub(QWidget):
    key, title, empty = "lphoto", TITLE, "Брось сюда фото"
    full = True
    want, least = (1100, 760), (940, 640)   # уже — переключатель режимов цепляет колонку настроек

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.kids, self.mode, self.files = {}, MODES[0][0], []
        self.nest, self.baked, self.given = None, (None, []), {}   # временные копии; (правки, их файлы); что куда уже отдали
        self.carrier = Work(self)            # переносит правки в соседний режим
        self.carrier.finished.connect(self.carried)
        self.bound = ""                      # куда переносим
        self.aside, self.gone_, self.sliding = False, 0.0, None   # колонка настроек спрятана во всех режимах сразу (photoframe)
        self.seg = Marked([(key, word, mark) for (key, word), mark in zip(MODES, ("gear", "wand", "person"))], self.mode, SWITCH_CELL, 40)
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
        if self.carrier.running or any(page.work.running for page in self.kids.values()):
            self.seg.select(self.mode)
            self.box.say("Дождись конца работы")
            return
        page, self.bound = self.active(), key
        if self.mode == "photo" and page.loaded() and page.dirty():      # правки ещё не файл: печём копию
            page.note()
            recipe = repr(page.now)
            if recipe != self.baked[0]:
                self.box.say("Переношу правки…")
                self.recipe = recipe
                return self.carrier.start(self.bake(page))
            return self.enter(self.baked[1])
        self.enter(self.fruit(page))

    def bake(self, page):
        """Работа: фото с правками во временные файлы с прежними именами."""
        self.nest = self.nest or tempfile.mkdtemp(prefix="lovi-photo-")
        paths, looks = list(page.paths), [page.look_for(p) for p in page.paths]
        looks[page.index] = dict(page.look)
        sources = [page.erased.get(p, p) for p in paths]
        nest = self.nest

        def job(progress, cancelled):
            made = []
            for n, (path, look, source) in enumerate(zip(paths, looks, sources)):
                progress(n / len(paths), "Переношу правки")
                if not photo.changed(look) and path == source:
                    made.append(path)
                    continue
                folder = tempfile.mkdtemp(dir=nest)
                target = photo.save(path, folder, look, cancelled, 98)
                name = os.path.join(folder, os.path.splitext(os.path.basename(source))[0] + os.path.splitext(target)[1])
                os.replace(target, name)
                made.append((name, source))
            return made
        return job

    def carried(self, made, error, stopped):
        if error or stopped or made is None:
            self.seg.select(self.mode)
            return self.box.say("Правки не перенеслись: " + error if error else "Остановлено")
        paths = []
        for item in made:
            if isinstance(item, tuple):
                ORIGIN[item[0]] = ORIGIN.get(item[1], item[1])
                item = item[0]
            paths.append(item)
        self.baked = (self.recipe, paths)
        self.enter(paths)

    @staticmethod
    def fruit(page):
        """Лучшее, что сейчас есть в режиме: готовое, а если его нет, то исходники."""
        if getattr(page, "items", None) is not None:         # «Увеличить»: у каждой картинки свой итог
            return [i["out"] if i["out"] and os.path.isfile(i["out"]) else i["path"] for i in page.items]
        ready = [p for p in page.outputs if os.path.isfile(p)]
        paths = list(getattr(page, "paths", []))
        return ready if ready and len(ready) == len(paths) else paths

    def enter(self, paths):
        """Показать режим bound с этими фото. То, что он сам же и отдал, обратно не несём: его правки живы."""
        key = self.bound
        self.active().hide()
        self.mode = key
        page = self.active()
        page.setGeometry(self.rect())
        page.show()
        page.refresh()
        paths = paths or ([] if page.loaded() else self.files)
        if paths and paths != self.given.get(key):
            own = key == "photo" and page.loaded() and paths in (self.baked[1], page.paths)
            if not own and paths != (page.paths if key == "photo" else self.fruit(page)):
                if key == "photo":
                    page.take_over(paths)
                else:
                    if page.loaded():
                        page.clear()
                    page.add(paths)
            self.given[key] = list(paths)
        self.seg.raise_()
        page.setFocus()

    def open_mode(self, key):
        """Открыть сразу нужный режим (из других мест программы)."""
        if key in dict(MODES) and key != self.mode:
            self.seg.select(key)
            self.pick(key)

    # --- то, что требует витрина от страницы ---
    def add(self, paths):
        self.files, self.given = list(paths), {}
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
        if self.carrier.running:
            self.carrier.cancel()
        if self.nest:
            shutil.rmtree(self.nest, ignore_errors=True)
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
