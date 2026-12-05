"""Сетевую работу — в фон, ответ — в окно."""
import threading

from PySide6.QtCore import QObject, Qt, Signal, Slot
from shiboken6 import isValid

from . import api

_post = None


class _Post(QObject):
    got = Signal(object)

    def __init__(self):
        super().__init__()
        self.got.connect(self._run, Qt.QueuedConnection)

    @Slot(object)
    def _run(self, call):
        call()


def run(owner: QObject, work, done):
    """work() в фоне; done(результат, ошибка) в потоке окна, если owner ещё жив."""
    global _post
    if _post is None:
        _post = _Post()
    post = _post

    def body():
        value, error = None, None
        try:
            value = work()
        except api.Failure as failure:
            error = failure
        except Exception as failure:  # неожиданное тоже должно дойти до окна
            error = api.Failure(type(failure).__name__)
        post.got.emit(lambda: isValid(owner) and done(value, error))

    threading.Thread(target=body, daemon=True).start()
