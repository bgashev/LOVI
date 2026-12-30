"""Какие инструменты человек открыл: их состояние, переход и закрытие с освобождением памяти."""
import os
import sys

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtWidgets import QWidget

from . import drafts as keep
from .island import COMPRESSOR, CONVERTER, LOADER, TOOLS
from .widgets import T

SECTIONS = {"loader": LOADER, "convert": CONVERTER, "compress": COMPRESSOR}
CARD = {"lphoto": "viewphoto", "lookphoto": "viewphoto"}          # ключ страницы → ключ карточки: имя и рисунок
SOFT = ("touchpad", "webcam")           # их же держит карточка в чате: останавливаем, но не разбираем


def memory():
    """Сколько памяти занимает программа, байт; 0 — узнать не вышло."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                    (name, ctypes.c_size_t) for name in ("peak", "now", "a", "b", "c", "d", "page", "peak_page")]
            box = Counters()
            box.cb = ctypes.sizeof(box)
            kernel = ctypes.WinDLL("kernel32")
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            ask = kernel.K32GetProcessMemoryInfo
            ask.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
            return box.now if ask(kernel.GetCurrentProcess(), ctypes.byref(box), box.cb) else 0
        if sys.platform == "darwin":
            import subprocess
            return int(subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True, timeout=2).stdout) * 1024
        with open("/proc/self/statm") as file:
            return int(file.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, AttributeError, IndexError):
        return 0


class State:
    """busy — идёт работа, share — её доля или None, unsaved — закроешь и потеряешь, draft — черновик сохранит сам."""

    def __init__(self, note="", busy=False, share=None, unsaved=False, draft=False):
        self.note, self.busy, self.share, self.unsaved, self.draft = note, busy, share, unsaved, draft


class Opened:
    def __init__(self, host):
        self.host = host
        self.keys = []          # в порядке открытия
        self.closing = {}       # ключ → страница: останавливается, потом разберём

    # --- что открыто ---
    def current(self):
        host = self.host
        if getattr(host, "state", "home") != "home":
            return ""
        section = getattr(host, "section", None)
        for key, number in SECTIONS.items():
            if section == number and section is not None:
                return key
        page = host.tools.page if section == TOOLS and hasattr(host, "tools") else None
        return page.key if page is not None and page.key != "llm" else ""

    def look(self):
        """Опросить программу: новое добавить, пропавшее убрать."""
        host = self.host
        if not hasattr(host, "tools"):
            return
        now = self.current()
        if now and now not in self.keys and now not in self.closing:
            self.keys.append(now)
        for kind, window in getattr(host, "viewers", {}).items():
            key = "view:" + kind
            if window.isVisible() and key not in self.keys:
                self.keys.append(key)
            elif not window.isVisible() and key in self.keys:
                self.keys.remove(key)
        for key in list(self.keys):
            if key not in SECTIONS and not key.startswith("view:") and key not in host.tools.pages:
                self.keys.remove(key)
        for key, page in list(self.closing.items()):
            if not self.working(key, page):
                del self.closing[key]
                self.dismantle(key, page)

    def card(self, key):
        """Ключ карточки: по нему имя и рисунок."""
        if key.startswith("view:"):
            return "view" + key[5:]
        return CARD.get(key, key)

    def name(self, key):
        if key == "lookphoto":
            return "Фото"
        card = self.card(key)
        found = next((c.name for c in self.host.tools.cards if c.key == card), None)
        if found:
            return found
        page = self.host.tools.pages.get(key)
        return getattr(page, "title", "") or key

    # --- состояние ---
    def working(self, key, page=None):
        host = self.host
        if key == "convert":
            return host.converter.state == "work"
        if key == "compress":
            return host.compressor.state == "work"
        page = page or host.tools.pages.get(key)
        if page is None:
            return False
        runner = getattr(page, "runner", None) if key == "clicker" else None
        return bool(page.work.running or key == "visor" and page.engine.on or hasattr(page, "viewer") and callable(getattr(page, "busy", None)) and page.busy() or runner is not None and runner.on or key == "record" and page.state in ("rec", "wait", "saving"))

    def state(self, key):
        host = self.host
        if key in SECTIONS:
            return State("Работает" if self.working(key) else "", self.working(key))
        if key.startswith("view:"):
            return State("В отдельном окне")
        page = host.tools.pages.get(key)
        if page is None:
            return State()
        if self.working(key):
            work = page.work
            word = "Следит за рукой" if key == "visor" else "Записывает экран" if key == "record" else "Нажимает" if key == "clicker" else getattr(work, "caption", "") or "Работает"
            return State(word, True, work.share if work.running else None)
        if key == "metro" and page.player.on or key == "viewplayer" and page.playing():
            return State("Играет")
        read = keep.READ.get(page.key)
        found = read(page) if read else None
        if found and found[1] != keep.CLEAN:
            return State("Не сохранено · " + os.path.basename(found[0]), draft=True)
        path = getattr(page, "path", "")
        name = os.path.basename(path) if isinstance(path, str) else ""
        edits = getattr(page, "edits", None) if key == "viewpdf" else None
        if edits is not None and edits.changed:
            return State("Не сохранено" + (" · " + name if name else ""), unsaved=True)
        return State(name)

    def shot(self, key):
        """Снимок экрана инструмента, каким его оставили. None — показать нечего."""
        host = self.host
        page = host.viewers.get(key[5:]) if key.startswith("view:") else {"convert": getattr(host, "converter", None), "compress": getattr(host, "compressor", None)}.get(key) or (
            None if key == "loader" else host.tools.pages.get(key))
        if page is None or page.width() < 60 or page.height() < 60:
            return None
        k = page.devicePixelRatioF()
        shot = QPixmap(page.size() * k)
        shot.setDevicePixelRatio(k)
        shot.fill(QColor(T["bg"]))                   # фон у страниц прозрачный: его рисует окно
        page.render(shot, QPoint(), QRegion(), QWidget.DrawChildren)
        return shot

    # --- перейти и закрыть ---
    def go(self, key):
        host = self.host
        if key.startswith("view:"):
            return host.viewers[key[5:]].present()
        if getattr(host, "state", "home") != "home":
            host.go_home()
        if key in SECTIONS:
            return host.set_section(SECTIONS[key])
        host.set_section(TOOLS)
        host.tools.open(key)

    def close(self, key):
        host = self.host
        if key.startswith("view:"):
            return host.viewers[key[5:]].close()
        if key not in self.keys:
            return
        if self.current() == key:
            if key in SECTIONS:
                host.set_section(TOOLS)
            host.tools.back()
        self.keys.remove(key)
        page = host.tools.pages.get(key)
        if key == "loader":                      # загрузки идут дальше своими строками
            return
        if self.working(key):
            if key == "convert":
                host.converter.cancel()
            elif key == "compress":
                host.compressor.cancel()
            else:
                self.stop(key, page)
        if self.working(key):
            self.closing[key] = page
        else:
            self.dismantle(key, page)

    def stop(self, key, page):
        if key == "clicker":
            page.runner.stop()
        elif key == "visor":
            page.engine.stop()
        elif hasattr(page, "viewer"):
            page.viewer.cancel()
        elif key == "record" and page.state == "rec":
            page.finish()                        # записанное сохраняется
        else:
            page.work.cancel()

    def dismantle(self, key, page):
        """Экран больше не нужен: остановить и разобрать, в следующий раз соберётся заново."""
        host = self.host
        if self.current() == key:                # пока останавливался, его открыли снова
            if key not in self.keys:
                self.keys.append(key)
            return
        if key in ("convert", "compress"):
            return (host.converter if key == "convert" else host.compressor).clear()
        if page is None or host.tools.pages.get(key) is not page:
            return
        if key in SOFT:
            return page.shutdown()
        if key == "metro" and page.player.on:
            page.player.stop()
        if hasattr(page, "shutdown"):
            page.shutdown()
        host.tools.pages.pop(key)
        page.hide()
        page.setAttribute(Qt.WA_TransparentForMouseEvents)
        page.deleteLater()
