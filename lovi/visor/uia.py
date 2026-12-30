"""Тонкая обёртка над UI Automation Windows без сторонних библиотек: той же службой пользуются экранные дикторы."""
import ctypes

class Automation:
    """Тонкая обёртка над UI Automation без сторонних библиотек."""

    def __init__(self):
        from ..hotkey import system
        self.system = system
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, 0)
        self.ole, self.maker = ole, ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1,
                                ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")),
                                ctypes.byref(self.maker)):
            raise OSError("UI Automation недоступна")

    def under(self, x, y):
        """(вид, (left, top, right, bottom)) элемента в точке экрана или None."""
        from ctypes import wintypes
        method, void = self.system.method, ctypes.c_void_p
        thing = void()
        if method(self.maker, 7, wintypes.POINT, ctypes.POINTER(void))(wintypes.POINT(int(x), int(y)),
                                                                     ctypes.byref(thing)) or not thing:
            return None
        try:
            kind, box = ctypes.c_int(), wintypes.RECT()
            if method(thing, 21, ctypes.POINTER(ctypes.c_int))(ctypes.byref(kind)):
                return None
            if method(thing, 43, ctypes.POINTER(wintypes.RECT))(ctypes.byref(box)):
                return None
            return kind.value, (box.left, box.top, box.right, box.bottom)
        finally:
            method(thing, 2)()

    def close(self):
        if self.maker:
            self.system.method(self.maker, 2)()
            self.maker = None
        self.ole.CoUninitialize()
