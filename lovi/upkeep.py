"""Чтобы программа не падала молча.

Python убирает мусор в том потоке, где он накопился. Если это фоновый поток, а в мусоре оказалось
окно, таймер или анимация, Qt удаляет их из чужого потока, и Windows закрывает программу. Поэтому
сборка мусора живёт только в главном потоке, по таймеру.

Если падение всё же случилось, его место остаётся в crash.log рядом с настройками."""
import faulthandler
import gc
import os

from PySide6.QtCore import QObject, QTimer

from . import store

EVERY = 400          # мс между проверками
_log = None


class Sweeper(QObject):
    """Сборка мусора по тем же порогам, что у Python, но всегда в главном потоке."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.limits = gc.get_threshold()
        gc.disable()
        self.timer = QTimer(self)
        self.timer.setInterval(EVERY)
        self.timer.timeout.connect(self.check)
        self.timer.start()
        self.young = self.middle = 0

    def check(self):
        if gc.get_count()[0] < max(self.limits[0], 700):
            return
        self.young += 1
        if self.young <= 10:
            return gc.collect(0)
        self.young, self.middle = 0, self.middle + 1
        if self.middle <= 10:
            return gc.collect(1)
        self.middle = 0
        gc.collect()


def keep_log():
    """Место падения пишется в файл: у собранной программы нет окна консоли."""
    global _log
    try:
        path = store.data_dir() / "crash.log"
        if path.exists() and path.stat().st_size:
            os.replace(path, path.with_name("crash-before.log"))
        _log = open(path, "w", encoding="utf-8")
        faulthandler.enable(_log, all_threads=True)
    except OSError:
        pass


FROZEN = 8          # с без ответа окна: записать, где стоим


class Pulse(QObject):
    """Чёрный ящик зависаний. Пока окно живо, оно отодвигает запись; замерло — в hang.log ложатся места всех потоков."""

    def __init__(self, parent=None, wait=FROZEN, path=None):
        super().__init__(parent)
        path = path or store.data_dir() / "hang.log"
        big = path.exists() and path.stat().st_size > 300_000
        self.wait, self.log = wait, open(path, "w" if big else "a", encoding="utf-8")
        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.beat)
        self.timer.start()
        self.beat()

    def beat(self):
        faulthandler.dump_traceback_later(self.wait, file=self.log)       # прошлый отсчёт при этом снимается

    def stop(self):
        self.timer.stop()
        faulthandler.cancel_dump_traceback_later()
        self.log.close()


def start(app):
    keep_log()
    try:
        app.pulse = Pulse(app)
        app.aboutToQuit.connect(app.pulse.stop)
    except OSError:
        pass
    app.sweeper = Sweeper(app)
