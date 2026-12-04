"""Один движок на всю программу: тикает раз в секунду, даже когда окно закрыто."""
import os

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal

from ..store import data_dir
from .engine import Engine

HISTORY = 90  # секунд на графике скорости


def home():
    return os.path.join(str(data_dir()), "torrents")


def pending():
    """Остались ли загрузки с прошлого раза."""
    try:
        return any(name.endswith(".resume") for name in os.listdir(home()))
    except OSError:
        return False


class Service(QObject):
    updated = Signal()
    finished = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine = Engine(home())
        self.items, self.down, self.up = [], [0] * HISTORY, [0] * HISTORY
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.alive = True

    def save_folder(self):
        saved = self.engine.config["save_path"]
        if saved and os.path.isdir(saved):
            return saved
        base = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        return os.path.join(base or os.path.expanduser("~"), "LOVI Торренты")

    def tick(self):
        if not self.alive:
            return
        for name in self.engine.tick():
            self.finished.emit(name)
        self.refresh()
        self.down = [*self.down[1:], sum(i.down for i in self.items)]
        self.up = [*self.up[1:], sum(i.up for i in self.items)]
        self.updated.emit()

    def refresh(self):
        self.items = sorted(self.engine.snapshot(), key=lambda i: (i.finished, i.name.casefold()))

    def busy(self):
        return self.alive and self.engine.busy()

    def stop(self):
        if self.alive:
            self.alive = False
            self.timer.stop()
            self.engine.shutdown()
