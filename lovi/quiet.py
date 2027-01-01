"""Автообновление программы: тихо скачать и поставить, когда это никому не мешает.

Ставим только в два момента: человек сам вышел из LOVI — или LOVI спрятана в трей, дел нет,
за компьютером никого AWAY секунд и на экране нет игры, видео или презентации. Без окна LOVI
(Dock, виджеты, персонаж) тем же занят лёгкий процесс: Light."""
import ctypes
import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer

from . import __version__, appupdate
from . import journal

KEY = "autoupdate"
TRIED = "autoupdate_tried"      # «откуда>куда» уже ставили тихо и не вышло: второй раз только по кнопке
AWAY = 10 * 60
NAP = 5 * 60              # столько без мыши и клавиатуры — Dock и персонаж дремлют


def on(settings) -> bool:
    return bool(settings.get(KEY)) and appupdate.enabled()


def pair(version: str) -> str:
    return f"{__version__}>{version}"


def able() -> bool:
    """Mac не заменит программу, открытую из образа: тогда обновляем обычным путём, с объяснением."""
    if sys.platform != "darwin":
        return True
    try:
        from . import macupdate
        return macupdate.movable(macupdate.bundle())
    except Exception:
        return False


def may_try(settings, version: str) -> bool:
    return on(settings) and settings.get(TRIED) != pair(version) and able()


def idle_seconds() -> float:
    """Сколько секунд не трогали мышь и клавиатуру. Не узнали — считаем, что человек здесь."""
    try:
        if sys.platform == "win32":
            class Last(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
            last = Last(ctypes.sizeof(Last), 0)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
                return 0.0
            return ((ctypes.windll.kernel32.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000
        if sys.platform == "darwin":
            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            since = cg.CGEventSourceSecondsSinceLastEventType
            since.restype, since.argtypes = ctypes.c_double, [ctypes.c_int32, ctypes.c_uint32]
            return since(0, 0xFFFFFFFF)     # вся сессия, любое событие
    except Exception:
        journal.note()
    return 0.0


def resting() -> bool:
    """Человека нет у компьютера: всё, что живёт на столе, может дремать. В проверках без экрана — никогда."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    return idle_seconds() >= NAP


def fullscreen() -> bool:
    if sys.platform != "win32":
        return False
    state = ctypes.c_int(0)
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)


def away() -> bool:
    return idle_seconds() >= AWAY and not fullscreen()


def holds(page) -> bool:
    """На странице инструмента что-то открыто: перезапуск это потерял бы."""
    for name in ("dirty", "path", "paths", "files", "items", "source", "document", "project.clips"):
        value = page
        for step in name.split("."):
            value = getattr(value, step, None)
        if name == "dirty" and callable(value):
            try:
                value = value()
            except Exception:
                value = True
        elif callable(value):
            continue
        try:
            if value:
                return True
        except Exception:
            return True
    return False


def timing() -> bool:
    from .timer import engine
    clock = engine._shared
    return clock is not None and bool(clock.running or clock.awake)


def busy(window) -> bool:
    """Есть ли в главной программе то, что установка оборвала бы. Не смогли узнать — занята."""
    try:
        from . import taskdock
        if window.installing or window.updating() or window.recording() or timing():
            return True
        if taskdock.collect(window):
            return True
        if getattr(getattr(window, "hotkey", None), "running", None):
            return True
        if any(view.isVisible() for view in window.viewers.values()):
            return True
        for screen, loaded in ((window.converter, window.converter.list.items),
                               (window.compressor, window.compressor.entries)):
            if screen.state == "work" or screen.state == "setup" and loaded:
                return True
        if window.radar.sending:
            return True
        hub = window.phone_page.hub
        if hub is not None and hub.busy:
            return True
        near = getattr(window, "nearby", None)
        if near is not None and any(time.monotonic() - g["at"] < 120 for g in list(near.grants.values())):
            return True
        return any(holds(page) for page in window.tools.pages.values())
    except Exception:
        sys.excepthook(*sys.exc_info())
        return True


class Light(QObject):
    """То же самое в лёгком процессе: проверить, скачать, дождаться тишины и уйти на установку."""
    EVERY = 60 * 60

    def __init__(self, life):
        super().__init__(life)
        self.life, self.found, self.working, self.checked = life, None, False, float("-inf")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60 * 1000)

    def fetch(self):
        try:
            release = appupdate.check()
            if release and may_try(self.life.host.settings, release["version"]):
                self.found = (release["version"], str(appupdate.download(release)))
        except Exception:
            journal.note()                        # нет сети: попробуем через час
        finally:
            self.working = False

    def tick(self):
        if self.life.leaving or self.working or not on(self.life.host.settings):
            return
        if self.found is None:
            if time.monotonic() - self.checked >= self.EVERY:
                self.checked, self.working = time.monotonic(), True
                threading.Thread(target=self.fetch, daemon=True).start()
            return
        version, path = self.found
        hotkey = self.life.host.hotkey
        if not may_try(self.life.host.settings, version) or timing() or getattr(hotkey, "running", None) or not away():
            return
        self.life.host.set_option(TRIED, pair(version))
        self.life.after = (path, "light")
        self.life.leave(handover=False)
