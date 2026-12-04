"""LOVI CDR: быстро посмотреть макет CorelDRAW без самого CorelDRAW."""
import os
import threading

from PySide6.QtCore import QByteArray, Qt, Signal
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog

from ..store import data_dir
from ..widgets import label
from . import cdrfile
from .base import ViewerWindow
from .photo import Canvas


class Viewer(ViewerWindow):
    kind = "cdr"
    ready = Signal(str, object, str)

    def __init__(self, host=None):
        super().__init__(host)
        self.canvas = Canvas()
        self.canvas.note = "Брось сюда .cdr или нажми «Открыть»"
        self.root.addWidget(self.canvas, 1)
        self.info = label("", "muted")
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setFixedHeight(26)
        self.root.addWidget(self.info)
        self.images, self.page, self.about = [], 0, ""
        self.action("prev", "Лист назад", "←", lambda: self.turn_page(-1))
        self.action("next", "Лист вперёд", "→", lambda: self.turn_page(1))
        self.action("zoom_out", "Дальше", "−", lambda: self.canvas.set_zoom(self.canvas.scale() / 1.25))
        self.action("zoom_in", "Ближе", "+", lambda: self.canvas.set_zoom(self.canvas.scale() * 1.25))
        self.action("fit", "Вписать", "0", self.canvas.fit)
        self.action("turn", "Повернуть", "R", lambda: self.canvas.turn(1))
        self.action("extract", "Сохранить PNG", "Ctrl+S", self.export)
        self.canvas.changed.connect(self.update_info)
        self.canvas.swipe.connect(self.turn_page)
        self.ready.connect(self.show_file)
        for keys, slot in (("Left", lambda: self.turn_page(-1)), ("Right", lambda: self.turn_page(1)),
                           ("PgUp", lambda: self.step(-1)), ("PgDown", lambda: self.step(1)),
                           ("+", lambda: self.canvas.set_zoom(self.canvas.scale() * 1.25)),
                           ("=", lambda: self.canvas.set_zoom(self.canvas.scale() * 1.25)),
                           ("-", lambda: self.canvas.set_zoom(self.canvas.scale() / 1.25)),
                           ("0", self.canvas.fit), ("R", lambda: self.canvas.turn(1)),
                           ("F", self.toggle_full), ("Ctrl+S", self.export),
                           (QKeySequence.Copy, self.copy)):
            QShortcut(QKeySequence(keys), self, activated=slot)

    def load(self, path):
        self.opened(path)
        self.images, self.page, self.about = [], 0, ""
        self.canvas.note = "Открываю…"
        self.canvas.set(QImage())
        self.info.setText("")

        def work():
            try:
                found = cdrfile.read(path)
                images = [QImage.fromData(QByteArray(data)) for data in found["images"]]
                images = [i for i in images if not i.isNull()]
                weight = found["size"]
                heavy = (f"{weight / 1048576:.1f} МБ" if weight >= 1048576
                         else f"{max(1, weight // 1024)} КБ")
                about = " · ".join(x for x in (found["version"], heavy) if x)
            except (OSError, ValueError):
                images, about = None, ""
            try:
                self.ready.emit(path, images, about)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def show_file(self, path, images, about):
        if path != self.path:
            return
        self.about = about
        if images is None:
            self.canvas.note = "Это не похоже на файл CorelDRAW"
        elif not images:
            self.canvas.note = ("Внутри нет картинки-превью. Пересохрани макет в CorelDRAW "
                                "с включённым эскизом.")
        else:
            self.images, self.canvas.note = images, ""
            self.canvas.set(images[0])
        self.update_info()
        self.canvas.update()

    def turn_page(self, by):
        if len(self.images) > 1:
            self.page = (self.page + by) % len(self.images)
            self.canvas.set(self.images[self.page])
        else:
            self.step(by)  # лист один: листаем файлы папки

    def update_info(self):
        if not self.images:
            return self.info.setText(self.about)
        image = self.images[self.page]
        pages = f"лист {self.page + 1} из {len(self.images)} · " if len(self.images) > 1 else ""
        self.info.setText(f"{pages}{self.about} · превью {image.width()} × {image.height()} · "
                          f"{round(self.canvas.scale() * 100)}%")

    def preview_file(self):
        """Текущий лист как PNG для инструментов LOVI."""
        if not self.images:
            return None
        folder = os.path.join(str(data_dir()), "cdr-preview")
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(self.path))[0]
        target = os.path.join(folder, f"{stem}-{self.page + 1}.png")
        return target if self.images[self.page].save(target) else None

    def export(self):
        if not self.images:
            return
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить превью", stem + ".png",
                                                "PNG (*.png)")
        if target:
            if not target.lower().endswith(".png"):
                target += ".png"
            self.say("Сохранено" if self.images[self.page].save(target)
                     else "Не получилось сохранить")

    def copy(self):
        if self.images:
            QApplication.clipboard().setImage(self.images[self.page])
            self.say("Картинка в буфере обмена")

    def send(self, key):
        target = self.preview_file()
        if target:
            self.to_tool(key, target)

    def lovi_entries(self):
        if not self.images:
            return []
        return [("Превью в «Растр в вектор»", lambda: self.send("vector")),
                ("Превью увеличить без мыла", lambda: self.send("upscale")),
                ("Превью в фоторедактор", lambda: self.send("photo")),
                ("Скопировать картинку", self.copy), ("Сохранить PNG…", self.export)]
