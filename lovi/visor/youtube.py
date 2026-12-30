"""Лайк и дизлайк на YouTube. Клавиш для них у YouTube нет, поэтому кнопку находим в окне браузера
по имени (UI Automation) и нажимаем. Только Windows; в остальных системах жест ничего не делает."""
import ctypes
import sys
import threading

from .magnet import Automation

AVAILABLE = sys.platform == "win32"
BUTTON = 50000


def matches(name, what):
    """Та ли это кнопка: имя у неё на языке интерфейса YouTube."""
    low = name.lower()
    if "comment" in low or "комментар" in low:
        return False
    dislike = any(word in low for word in ("dislike", "не нрав", "не понрав"))
    if what == "dislike":
        return dislike
    return not dislike and any(word in low for word in ("like this", "нравится", "понравилось", "ұнайды"))


def find_and_press(what):
    """True, если кнопку нашли и нажали."""
    from ..hotkey import system
    method, void = system.method, ctypes.c_void_p
    window = ctypes.windll.user32.GetForegroundWindow()
    if not window:
        return False
    auto = Automation()
    root, condition, found = void(), void(), void()
    try:
        if method(auto.maker, 6, void, ctypes.POINTER(void))(window, ctypes.byref(root)) or not root:
            return False
        if method(auto.maker, 21, ctypes.POINTER(void))(ctypes.byref(condition)):
            return False
        if method(root, 6, ctypes.c_int, void, ctypes.POINTER(void))(4, condition, ctypes.byref(found)) or not found:
            return False
        count = ctypes.c_int()
        method(found, 3, ctypes.POINTER(ctypes.c_int))(ctypes.byref(count))
        for i in range(min(count.value, 4000)):
            item = void()
            if method(found, 4, ctypes.c_int, ctypes.POINTER(void))(i, ctypes.byref(item)) or not item:
                continue
            try:
                if press(method, item, what):
                    return True
            finally:
                method(item, 2)()
        return False
    finally:
        for thing in (found, condition, root):
            if thing:
                method(thing, 2)()
        auto.close()


def press(method, item, what):
    void = ctypes.c_void_p
    kind, hidden, line = ctypes.c_int(), ctypes.c_int(), void()
    method(item, 21, ctypes.POINTER(ctypes.c_int))(ctypes.byref(kind))
    if kind.value != BUTTON:
        return False
    method(item, 38, ctypes.POINTER(ctypes.c_int))(ctypes.byref(hidden))
    if hidden.value:
        return False
    method(item, 23, ctypes.POINTER(void))(ctypes.byref(line))
    if not line:
        return False
    name = ctypes.wstring_at(line)
    oil = ctypes.WinDLL("oleaut32")
    oil.SysFreeString.argtypes = [void]
    oil.SysFreeString(line)
    if not matches(name, what):
        return False
    for pattern, call in ((10000, 3), (10015, 3)):          # «нажать» или «переключить»
        handle = void()
        if not method(item, 16, ctypes.c_int, ctypes.POINTER(void))(pattern, ctypes.byref(handle)) and handle:
            try:
                return not method(handle, call)()
            finally:
                method(handle, 2)()
    return False


def press_later(what):
    """В своём потоке: поиск кнопки в большой странице занимает заметное время."""
    if not AVAILABLE:
        return

    def work():
        try:
            find_and_press(what)
        except (OSError, ValueError):
            pass
    threading.Thread(target=work, daemon=True, name="visor-like").start()
