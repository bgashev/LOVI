"""То, что про экран знает только сама система: мониторы, окна, разрешения, горячие клавиши."""
import ctypes
import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, Signal

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"


def monitors():
    """Windows: прямоугольники мониторов в настоящих пикселях, слева направо."""
    from ctypes import wintypes
    user = ctypes.windll.user32
    found = []
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def add(_m, _dc, rect, _data):
        r = rect.contents
        found.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    user.EnumDisplayMonitors(None, None, kind(add), 0)
    return sorted(found)


def windows():
    """Открытые окна других программ: [(номер, заголовок)]."""
    if MAC:
        from .. import macwin
        return [(number, title) for number, title, _, _ in macwin.windows()]
    if not WINDOWS:
        return []
    from ctypes import wintypes
    user, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    found, own = [], os.getpid()
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def add(handle, _):
        if not user.IsWindowVisible(handle) or user.IsIconic(handle):
            return True
        length = user.GetWindowTextLengthW(handle)
        if not length:
            return True
        hidden = ctypes.c_int()
        dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(hidden), 4)  # скрытые UWP
        process = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(process))
        text = ctypes.create_unicode_buffer(length + 1)
        user.GetWindowTextW(handle, text, length + 1)
        if not hidden.value and process.value != own and text.value != "Program Manager":
            found.append((int(handle), text.value))
        return True

    user.EnumWindows(kind(add), 0)
    return found


def window_rect(handle):
    """Видимые границы окна (без невидимой тени): на Windows в настоящих пикселях, на Mac в точках экрана."""
    if MAC:
        from .. import macwin
        found = macwin.find(handle)
        return found[3] if found else None
    from ctypes import wintypes
    rect = wintypes.RECT()
    handle = wintypes.HWND(handle)
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(handle, 9, ctypes.byref(rect),
                                                  ctypes.sizeof(rect)):
        if not ctypes.windll.user32.GetWindowRect(handle, ctypes.byref(rect)):
            return None
    if rect.right - rect.left < 16 or rect.bottom - rect.top < 16:
        return None
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def raise_window(handle):
    if MAC:
        from .. import macwin
        found = macwin.find(handle)
        if found:
            macwin.activate(found[2])
        return
    from ctypes import wintypes
    user = ctypes.windll.user32
    if user.IsIconic(wintypes.HWND(handle)):
        user.ShowWindow(wintypes.HWND(handle), 9)
    user.SetForegroundWindow(wintypes.HWND(handle))


def hide_from_capture(widget):
    """Windows 10 2004+: окно видно человеку, но не попадает в запись."""
    if not WINDOWS:
        return False
    from ctypes import wintypes
    try:
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(
            wintypes.HWND(int(widget.winId())), 0x11))
    except Exception:
        return False


def screen_allowed(ask=False):
    """macOS: разрешена ли запись экрана. ask — показать системный запрос."""
    if not MAC:
        return True
    try:
        graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        graphics.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        if graphics.CGPreflightScreenCaptureAccess():
            return True
        if ask:
            graphics.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
            return bool(graphics.CGRequestScreenCaptureAccess())
        return False
    except (OSError, AttributeError):
        return True  # старая система без этой проверки


def open_screen_settings():
    subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security"
                            "?Privacy_ScreenCapture"], check=False)


class Hotkeys(QObject):
    """Ctrl+Shift+R — начать и остановить, Ctrl+Shift+P — пауза. Работают из любой программы.

    Windows — поток со своим циклом сообщений, Mac — mackeys (нужен «Универсальный доступ»)."""
    record = Signal()
    pause = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread, self.thread_id, self.working = None, 0, False
        self.up = threading.Event()

    def start_mac(self):
        if self.thread:
            return self.working
        from .. import mackeys
        down = set()
        ctrl, shift = {mackeys.Key.ctrl, mackeys.Key.ctrl_r}, {mackeys.Key.shift, mackeys.Key.shift_r}

        def press(key):
            what = key.vk if hasattr(key, "char") else key
            fresh = what not in down                # повтор зажатой клавиши не считаем
            down.add(what)
            signal = {15: self.record, 35: self.pause}.get(getattr(key, "vk", None)) if hasattr(key, "char") else None
            if signal is not None and fresh and down & ctrl and down & shift:
                signal.emit()

        def release(key):
            down.discard(key if not hasattr(key, "char") else key.vk)
        self.thread = mackeys.keyboard.Listener(on_press=press, on_release=release)
        self.thread.start()
        self.working = mackeys.trusted()
        if not self.working:                        # без доступа слушать нечем: в другой раз попробуем снова
            self.thread = None
        return self.working

    def start(self):
        if MAC:
            return self.start_mac()
        if not WINDOWS or self.thread:
            return self.working
        self.up.clear()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        self.up.wait(2)
        return self.working

    def listen(self):
        from ctypes import wintypes
        user = ctypes.windll.user32
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        user.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # завести очередь
        mods = 0x0002 | 0x0004 | 0x4000  # Ctrl, Shift, без повторов
        first = user.RegisterHotKey(None, 1, mods, ord("R"))
        second = user.RegisterHotKey(None, 2, mods, ord("P"))
        self.working = bool(first and second)
        self.up.set()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0312:  # WM_HOTKEY
                (self.record if message.wParam == 1 else self.pause).emit()
        user.UnregisterHotKey(None, 1)
        user.UnregisterHotKey(None, 2)

    def stop(self):
        if MAC and self.thread:
            self.thread.stop()
        if self.thread and self.thread_id:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread.join(1)
        self.thread, self.thread_id, self.working = None, 0, False
