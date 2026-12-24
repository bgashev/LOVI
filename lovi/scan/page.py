"""«Сканер» среди инструментов: шапка, размер окна и связь с программой."""
import os
from pathlib import Path

from PySide6.QtCore import QTimer

from ..studio import FullPage
from .desk import Desk

PAPER = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")


class ScanPage(FullPage):
    key, title, empty = "scanner", "Сканер", "Фото и PDF"
    want, least = (1200, 830), (1020, 740)
    many = True

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        settings = box.host.settings
        self.desk = Desk(self, settings.get("scanner"))
        self.desk.folder = self.scans
        self.desk.settings = lambda: {"screentext_langs": settings["screentext_langs"]} if "screentext_langs" in settings else {}
        self.desk.reveal = self.show_file
        self.desk.left.connect(box.back)
        self.desk.remember.connect(self.keep)
        self.desk.send.connect(self.give)
        self.desk.saved.connect(lambda made: self.outputs.extend(made.get("files", ())))
        self.live = False
        self.away = QTimer(self)            # ушли из инструмента: камеру телефона отпускаем, листы остаются
        self.away.setSingleShot(True)
        self.away.setInterval(20_000)
        self.away.timeout.connect(self.let_go)
        self.arrange()

    def scans(self):
        own = self.desk.options["folder"]
        if own and os.path.isdir(own):
            return own
        folder = self.box.host.settings.get("folder") or os.path.expanduser("~")
        return os.path.join(folder, "Сканы")

    def keep(self, options):
        self.box.host.set_option("scanner", options)

    def show_file(self, path):
        show = getattr(self.box.host, "reveal_path", None)
        show(Path(path)) if show else Desk.reveal(self.desk, path)

    def give(self, files, where):
        if where == "llm":
            self.box.waiting = list(files)
            self.box.to_chat()
        else:
            self.box.send(files, where)

    def arrange(self):
        if hasattr(self, "desk"):
            self.desk.setGeometry(self.rect())
            self.back_btn.raise_()
            if not self.back_btn.isHidden():
                self.back_btn.setGeometry()

    def showEvent(self, event):
        super().showEvent(event)
        self.away.stop()
        if not self.live:
            self.live = True
            self.desk.start()
            self.back_btn.raise_()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.live:
            self.away.start()

    def let_go(self):
        self.live = False
        self.desk.slow.stop()
        self.desk.session.close_link()

    def refresh(self):
        super().refresh()
        self.desk.setFocus()

    def paintEvent(self, _):
        pass                                # всё рисует холст

    def status(self):
        return ""

    def add(self, paths):
        paths = [p for p in paths if p.lower().endswith(PAPER)]
        if paths:
            self.desk.result = None
            self.desk.session.bring(paths)

    def browse(self):
        self.desk.browse()

    def clear(self):
        self.desk.fresh()

    def loaded(self):
        return bool(self.desk.session.pages)

    def shutdown(self):
        self.desk.shutdown()
