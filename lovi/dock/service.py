"""Док целиком: настройки, запуск, место на экране, панель задач. Живёт вместе с программой."""
import os
import subprocess

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .. import background
from ..hotkey import system
from . import keeper, shelf, signs, win

HIDDEN = "dock_taskbar"           # в настройках: панель спрятали мы, и каким было её состояние


class Dock(QObject):
    changed = Signal()
    said = Signal(str)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.state, self.bar, self.room, self.watcher, self.wall = host, shelf.load(), None, win.Room(), None, None
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(400)
        self.later.timeout.connect(lambda: shelf.save(self.state))
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _: QTimer.singleShot(600, self, self.refresh))
        app.screenRemoved.connect(lambda _: QTimer.singleShot(600, self, self.refresh))
        app.primaryScreenChanged.connect(lambda _: QTimer.singleShot(600, self, self.refresh))
        self.heal()
        self.refresh(False)

    def heal(self):
        """Прошлый раз программа не вернула панель задач: вернуть сейчас."""
        if win.WINDOWS and HIDDEN in self.settings and not (self.state["on"] and self.state["bar"]):
            self.taskbar(True)

    @property
    def settings(self):
        return getattr(self.host, "settings", None) if getattr(self.host, "settings", None) is not None else {}

    def paper(self, screen):
        """Размытые обои под стекло: та же заготовка, что у виджетов."""
        if self.wall is None:
            from ..widget.desk import Paper
            self.wall = Paper()
        return self.wall.under(screen)

    # --- перемены ---
    def set(self, **what):
        if what.get("wild"):                                     # необычные доки живут снизу и сверху
            if what.get("pos", self.state["pos"]) not in ("b", "t"):
                what["pos"] = "b"
        elif what.get("pos", "b") not in ("b", "t") or "style" in what:       # поставили сбоку или выбрали обычный стиль
            what["wild"] = ""
        if what.get("sign"):                                     # перерисованные уже в одном стиле
            what["mono"] = False
        elif what.get("mono"):
            what["sign"] = ""
        self.state.update(what)
        self.keep()
        self.refresh()

    def resign(self, name):
        """Другой знак этой программе: сам знак, буква, свой значок серым."""
        item = next((i for i in self.state["items"] if i["id"] == name), None)
        if item is None:
            return
        row = [v for v in signs.VARIANTS if v != "letter" or signs.find(item)]          # знака нет: он и так буква
        item["sg"] = row[(row.index(item.get("sg", "")) + 1) % len(row)] if item.get("sg", "") in row else ""
        self.keep()
        if self.bar is not None:
            self.bar.moving = True

    def keep(self):
        self.later.start()
        self.changed.emit()

    def refresh(self, greet=True):
        """greet — док включил человек, а не запуск программы: показать его хотя бы на миг."""
        on = self.state["on"]
        if on and self.bar is None:
            from .bar import Bar
            self.bar = Bar(self, greet)
            self.keys(True)
        elif not on and self.bar is not None:
            self.keys(False)
            self.bar.farewell()
            self.bar = None
        if self.bar is not None:
            self.bar.restyle()
            self.keys(self.state["keys"])
        self.reserve()
        self.taskbar(not (on and self.state["bar"]))

    def reserve(self):
        """Развёрнутые окна не заходят под док. Если док прячется, место ему не нужно."""
        if self.bar is None or self.state["hide"] or not self.state["room"] or self.state["show"] != "always" or not self.state["top"]:
            return self.room.give()
        screen = self.bar.screen_()
        area, k = screen.geometry(), screen.devicePixelRatio()
        self.room.take(self.bar, self.state["pos"], (round(area.left()), round(area.top()), round(area.width() * k), round(area.height() * k)), round((self.bar.thick(self.state["size"]) + self.state["rise"] + self.bar.panel + 10) * k))

    # --- панель задач ---
    def taskbar(self, show):
        if not win.WINDOWS:
            return
        hidden = HIDDEN in self.settings
        if show and hidden:
            keeper.show(True, int(self.settings.pop(HIDDEN) or 0))
            self.remember()
            if self.watcher is not None:
                self.watcher.terminate()
                self.watcher = None
        elif not show:
            if not hidden:
                self.settings[HIDDEN] = keeper.state()
                self.remember()
            if self.watcher is None or self.watcher.poll() is not None:
                try:
                    self.watcher = keeper.post(int(self.settings[HIDDEN] or 0))
                except (OSError, subprocess.SubprocessError):         # сторож не встал: без него чужую панель не прячем
                    self.settings.pop(HIDDEN, None)
                    self.remember()
                    self.state["bar"] = False
                    self.said.emit("Не вышло спрятать панель задач: Windows не дала запустить сторожа")
                    return
            keeper.show(False)

    def mind_taskbar(self):
        """Проводник перезапустился и показал панель снова: спрятать ещё раз."""
        if win.WINDOWS and self.state["on"] and self.state["bar"] and HIDDEN in self.settings and keeper.seen():
            keeper.show(False)

    def remember(self):
        from .. import store
        store.save_settings(self.settings)

    # --- клавиши Alt+1…9 ---
    def keys(self, on):
        if not win.WINDOWS:
            return
        if getattr(self, "keys_on", False) == bool(on):
            return
        self.keys_on = bool(on)
        for n in range(1, 10):
            if on:
                system.user.RegisterHotKey(None, 0xD0C0 + n, 0x0001 | 0x4000, 0x30 + n)
            else:
                system.user.UnregisterHotKey(None, 0xD0C0 + n)
        app = QGuiApplication.instance()
        if on:
            self.filter = Keys(self.pressed)
            app.installNativeEventFilter(self.filter)
        elif getattr(self, "filter", None):
            app.removeNativeEventFilter(self.filter)

    def pressed(self, n):
        items = [i for i in self.state["items"] if i["k"] != "gap"]
        if self.bar is not None and n <= len(items):
            self.bar.press(items[n - 1]["id"])

    # --- состав ---
    def pin(self, item, place=None):
        """Закрепить. То же самое второй раз не ставим, а переносим на новое место."""
        items = self.state["items"]
        old = next((i for i in items if shelf.same(i, item)), None)
        place = len(items) if place is None else place
        if old is not None:
            place -= items.index(old) < place
            items.remove(old)
            shelf.forget(item) if item["path"] != old["path"] else None
            item = old
        elif len(items) >= shelf.MOST:
            return self.said.emit(f"В доке уже {shelf.MOST} значков")
        items.insert(max(0, min(len(items), place)), item)
        if self.bar is not None:
            self.bar.compose()
            self.bar.jump(item["id"])
        self.keep()
        return item

    def pin_paths(self, paths, place=None):
        done = 0
        for road in paths:
            item = shelf.pinned(road, win.resolve)
            if item is not None and self.pin(item, None if place is None else place + done):
                done += 1
        if not done:
            self.said.emit("Это закрепить не получилось")
        return done

    def unpin(self, name):
        item = next((i for i in self.state["items"] if i["id"] == name), None)
        if item is None:
            return
        self.state["items"].remove(item)
        shelf.forget(item)
        if self.bar is not None:
            self.bar.album.drop(name)
            self.bar.compose()
        self.keep()

    # --- запуск ---
    def launch(self, item):
        if item["k"] == "tool":
            self.host.wake()
            return self.host.tools.open(item["path"])
        path = item["path"]
        if item["k"] != "site" and not path.startswith("shell:") and not os.path.exists(path):
            path = item["target"] if item["target"] and os.path.exists(item["target"]) else ""
        if not path:
            return self.say(f"«{item['name']}» не нашёлся: его переместили или удалили")
        try:
            system.launch(path, item["args"])
        except system.Trouble as error:
            self.say(str(error))

    def do(self, deed, path):
        """Действие с файлом: открыть его в инструменте LOVI или убрать в корзину."""
        words, _, tool = deed
        if not tool:
            try:
                system.to_bin(path)
                self.say(f"«{os.path.basename(path)}» в корзине")
            except system.Trouble as error:
                self.say(str(error))
            return
        self.host.wake()
        self.host.tools.send([path], {"bridge": "phone"}.get(tool, tool))

    def empty_bin(self):
        confirm = getattr(self.host, "light_confirm", None)          # без LOVI окна, где спросить, нет
        if confirm is not None:
            return confirm("Очистить корзину?", "Файлы удалятся насовсем, вернуть их не получится", "Очистить", system.empty_bin)
        from ..llm.sure import Ask
        self.open_page()
        Ask(self.host.window() if hasattr(self.host, "window") else self.host, "Очистить корзину?", ["Файлы удалятся насовсем, вернуть их не получится"], yes="Очистить", on_yes=system.empty_bin)

    def say(self, words):
        self.said.emit(words)
        show = getattr(self.host, "notice", None)
        if show:
            show(words)

    def open_page(self):
        self.host.wake()
        self.host.tools.open("dock")

    def handover(self):
        """Отдать док другой копии LOVI: панель задач не возвращаем, чтобы она не мигала."""
        if self.later.isActive():
            self.later.stop()
            shelf.save(self.state)
        self.keys(False)
        self.room.give()
        if self.watcher is not None:
            keeper.hand(os.getpid())            # сторож дождётся преемника, а не вернёт панель сразу
            self.watcher = None
        if self.bar is not None:
            self.bar.farewell()
            self.bar = None

    def shutdown(self):
        if self.later.isActive():
            self.later.stop()
            shelf.save(self.state)
        self.keys(False)
        self.room.give()
        self.taskbar(True)
        if self.bar is not None:
            self.bar.farewell()
            self.bar = None


from PySide6.QtCore import QAbstractNativeEventFilter  # noqa: E402


class Keys(QAbstractNativeEventFilter):
    """Ловит Alt+цифру, где бы ни был человек."""

    def __init__(self, act):
        super().__init__()
        self.act = act

    def nativeEventFilter(self, kind, message):
        if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            from ctypes import wintypes
            one = wintypes.MSG.from_address(int(message))
            if one.message == 0x0312 and 0xD0C0 < one.wParam < 0xD0CA:
                self.act(one.wParam - 0xD0C0)
                return True, 0
        return False, 0


def shared(host):
    if getattr(host, "dock", None) is None:
        background.takeover(host)
        host.dock = Dock(host)
    return host.dock


def wake(host):
    """При запуске программы: док поднимаем, только если его включали. И возвращаем панель задач, если прошлый раз не успели."""
    if shelf.load()["on"] or HIDDEN in (getattr(host, "settings", None) or {}):
        shared(host)
