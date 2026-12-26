"""Файл держат над значком LOVI в панели задач: окно само выходит вперёд, чтобы было куда бросить.

У обычных окон это делает Windows, наше окно без рамки она не поднимает. Поэтому смотрим сами: кнопка мыши зажата не на
панели, курсор пришёл на панель и постоял над нашей кнопкой. Чья это кнопка, отвечает UI Automation. Поток почти всё время
спит: пока окно впереди, не делает ничего, а когда позади — только спрашивает, нажата ли мышь."""
import ctypes
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal

WINDOWS = sys.platform == "win32"
OWN = "bgashev.lovi"
TRAYS = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")
STAY = .4            # с над кнопкой: быстрее — случайно проехали


class Asker:
    """Чья кнопка под точкой. Своя на поток: COM не переносит чужих рук."""

    def __init__(self):
        from ctypes import wintypes
        self.user, self.w, self.maker = ctypes.WinDLL("user32"), wintypes, None
        self.user.WindowFromPoint.argtypes, self.user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
        self.user.GetAncestor.argtypes, self.user.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
        self.user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    def hand(self):
        spot = self.w.POINT()
        self.user.GetCursorPos(ctypes.byref(spot))
        return spot.x, spot.y

    def pressed(self):
        return bool(self.user.GetAsyncKeyState(2 if self.user.GetSystemMetrics(23) else 1) & 0x8000)

    def on_tray(self, x, y):
        top = self.user.GetAncestor(self.user.WindowFromPoint(self.w.POINT(x, y)), 2)
        name = ctypes.create_unicode_buffer(64)
        self.user.GetClassNameW(top, name, 64)
        return name.value in TRAYS

    def said(self, x, y):
        """(имя, ключ) того, что под точкой."""
        from .hotkey import system
        void = ctypes.c_void_p
        if self.maker is None:
            ole, maker = ctypes.WinDLL("ole32"), void()
            ole.CoInitializeEx(None, 0)
            if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1,
                                    ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")), ctypes.byref(maker)):
                return "", ""
            self.maker = maker
        thing, out, oil = void(), [], ctypes.WinDLL("oleaut32")
        oil.SysFreeString.argtypes = [void]
        if system.method(self.maker, 7, self.w.POINT, ctypes.POINTER(void))(self.w.POINT(x, y), ctypes.byref(thing)) or not thing:
            return "", ""
        try:
            for place in (23, 29):
                line = void()
                system.method(thing, place, ctypes.POINTER(void))(ctypes.byref(line))
                out.append(ctypes.wstring_at(line) if line else "")
                oil.SysFreeString(line)
        finally:
            system.method(thing, 2)()
        return tuple(out)

    def ours(self, x, y, title):
        name, key = self.said(x, y)
        return OWN in key.lower() or bool(title) and name.startswith(title)


class Comeback(QObject):
    wanted = Signal()

    def __init__(self, window, asker=None):
        super().__init__(window)
        self.title, self.aside, self.alive, self.asker = window.windowTitle(), False, True, asker
        self.wanted.connect(lambda: forward(window))
        if asker is None and WINDOWS:
            threading.Thread(target=self.watch, daemon=True).start()

    def stop(self):
        self.alive = False

    def watch(self):
        self.asker = self.asker or Asker()
        state = {}
        while self.alive:
            try:
                time.sleep(self.look(state, time.monotonic()) if self.aside else .3)
            except Exception:                    # программа под курсором не ответила: попробуем в следующий раз
                time.sleep(1)

    def look(self, state, now):
        """Один взгляд. Возвращает, через сколько секунд посмотреть снова."""
        if not self.asker.pressed():
            state.clear()
            return .12
        x, y = self.asker.hand()
        if not state:
            state.update(own=self.asker.on_tray(x, y), since=None, done=False)       # тянут сами кнопки панели: не наше дело
        if state["own"] or state["done"]:
            return .12
        if not self.asker.on_tray(x, y):
            state["since"] = None
        elif state["since"] is None or abs(x - state["x"]) > 40:
            state.update(since=now, x=x)
        elif now - state["since"] >= STAY:
            if self.asker.ours(x, y, self.title):
                state["done"] = True
                self.wanted.emit()
            else:
                state["since"] = now             # стоит над чужой кнопкой: спросим ещё раз позже, вдруг подвинется
        return .06


def forward(window):
    """Поднять окно над остальными, не отбирая мышь у того, кто тащит."""
    from PySide6.QtCore import Qt
    if window.isMinimized():
        window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
    window.show()
    window.raise_()
    if WINDOWS:
        user, own = ctypes.WinDLL("user32"), ctypes.c_void_p(int(window.winId()))
        user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_uint]
        for place in (-1, -2):                   # чужой программе вперёд нельзя: на миг поверх всех и сразу обратно в общий ряд
            user.SetWindowPos(own, ctypes.c_void_p(place), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)
