"""Один движок на всю программу: тикает раз в секунду, даже когда окно закрыто."""
import os

from PySide6.QtCore import QFile, QObject, QStandardPaths, QTimer, Signal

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
    said = Signal(str)
    BACK = 8000                     # столько можно вернуть убранное, мс

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine = Engine(home())
        self.items, self.down, self.up = [], [0] * HISTORY, [0] * HISTORY
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.alive = True
        self.away, self.wipe = [], False        # что убрали последним и стирать ли файлы
        self.bye = QTimer(self)
        self.bye.setSingleShot(True)
        self.bye.timeout.connect(self.let_go)

    # --- убрать, вернуть ---
    def put_away(self, keys):
        self.let_go()
        self.away, self.wipe = [k for k in keys if k in self.engine.handles], False
        for key in self.away:
            self.engine.put_away(key)
        self.bye.start(self.BACK)
        self.refresh()

    def bring_back(self):
        self.bye.stop()
        for key in self.away:
            if key in self.engine.gone:
                self.engine.bring_back(key)
        self.away, self.wipe = [], False
        self.refresh()

    def with_files(self):
        """Стереть и файлы. Ещё несколько секунд можно передумать."""
        self.wipe = True
        self.bye.start(self.BACK)

    def let_go(self):
        """Время вышло: убираем насовсем. Файлы — в корзину, а не мимо неё."""
        self.bye.stop()
        keys, wipe, self.away, self.wipe = self.away, self.wipe, [], False
        for key in keys:
            if key in self.engine.gone:
                paths = self.engine.roots(key) if wipe else []
                self.engine.let_go(key)
                if paths:
                    QTimer.singleShot(400, lambda paths=paths: self.to_bin(paths))

    def to_bin(self, paths, tries=12):
        left = [p for p in paths if os.path.exists(p) and not QFile.moveToTrash(p)]
        if left and tries:              # движок ещё держит файл открытым
            QTimer.singleShot(500, lambda: self.to_bin(left, tries - 1))
        elif left:
            self.said.emit("Файлы не убрались в корзину: они заняты другой программой")

    def all_paused(self):
        return not any(not (i.finished or i.paused or i.held) for i in self.items)

    def pause_all(self, on):
        for item in self.items:
            if not item.finished and not item.held and item.paused != on:
                self.engine.pause(item.key) if on else self.engine.resume(item.key)
        self.refresh()

    def left(self):
        """Сколько секунд до конца всего списка; None — не понять."""
        need = sum(i.size - i.done for i in self.items if not (i.finished or i.paused or i.held))
        speed = sum(self.down[-8:]) / 8
        return need / speed if need > 0 and speed > 2048 else None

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
        self.items = sorted(self.engine.snapshot(), key=lambda i: (i.finished, i.place if i.place >= 0 else 0, -i.added, i.name.casefold()))

    def busy(self):
        return self.alive and self.engine.busy()

    def stop(self):
        if self.alive:
            self.let_go()
            self.alive = False
            self.timer.stop()
            self.engine.shutdown()
