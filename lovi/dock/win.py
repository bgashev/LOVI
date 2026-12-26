"""Что доку нужно от Windows: какие окна открыты, живые миниатюры, место у края экрана, громкость звука."""
import ctypes
import os
import re
import sys

from ..hotkey import system

WINDOWS = sys.platform == "win32"
QUIET = ("textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost", "lockapp", "systemsettings_hidden")


def full(pid):
    """Полный путь программы по номеру процесса."""
    from ctypes import wintypes
    handle = system.kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        name, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return name.value if system.kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)) else ""
    finally:
        system.kernel.CloseHandle(handle)


def opened():
    """[(окно, заголовок, путь программы)] — то, что показала бы панель задач, верхние первыми."""
    if not WINDOWS:
        return []
    from ctypes import wintypes
    user, found, own = system.user, [], os.getpid()
    cloak = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute
    cloak.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    def pid_of(window):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        return pid.value

    def inside(window):
        """Приложение из магазина живёт внутри чужой рамки: настоящая программа — у дочернего окна."""
        frame, real = pid_of(window), []

        def one(child, _):
            if pid_of(child) != frame:
                real.append(pid_of(child))
                return False
            return True
        user.EnumChildWindows(window, system.ENUM(one), 0)
        return real[0] if real else frame

    def one(window, _):
        style = user.GetWindowLongW(window, -20)
        if not user.IsWindowVisible(window) or style & 0x80 or user.GetWindow(window, 4) and not style & 0x40000 or style & 0x08000000:
            return True
        hidden = wintypes.DWORD()
        cloak(window, 14, ctypes.byref(hidden), 4)
        title = ctypes.create_unicode_buffer(300)
        if hidden.value or not user.GetWindowTextW(window, title, 300):
            return True
        pid = pid_of(window)
        road = full(pid)
        if os.path.basename(road).lower() == "applicationframehost.exe":
            road = full(inside(window)) or road
        stem = os.path.splitext(os.path.basename(road))[0].lower()
        if pid != own and road and stem not in QUIET and not (stem == "explorer" and title.value == "Program Manager"):
            found.append((int(window), title.value, road))
        return True
    user.EnumWindows(system.ENUM(one), 0)
    return found


def count_in(title):
    """Сколько непрочитанного: многие программы сами пишут это в заголовке, «(3) Telegram»."""
    got = re.match(r"^\s*[\(\[](\d{1,4})\+?[\)\]]\s", title) or re.search(r"\s[\(\[](\d{1,4})\+?[\)\]]\s*(?:$|[-–—|])", title)
    return int(got[1]) if got else 0


def resolve(link):
    """Куда ведёт ярлык."""
    from PySide6.QtCore import QFileInfo
    return os.path.normpath(QFileInfo(link).symLinkTarget()) if QFileInfo(link).symLinkTarget() else ""


def panel(screen):
    """Сколько точек снизу этого экрана занимает панель задач Windows. 0 — её нет, спрятана или прячется сама."""
    if not WINDOWS:
        return 0
    from . import keeper
    try:
        area, k = screen.geometry(), screen.devicePixelRatio()
        low, left, right = area.top() + area.height() * k, area.left(), area.left() + area.width() * k
        if keeper.state() == 1:
            return 0
        for window in keeper.bars():
            x, y, wide, high = system.rect(window)
            if system.user.IsWindowVisible(window) and wide > high and left - 4 <= x < right and abs(y + high - low) < 4:
                return round(high / k)
    except (OSError, AttributeError):
        pass
    return 0


def covered(screen):
    """Развёрнута ли на этом экране программа без рамки: фильм, игра, презентация."""
    if not WINDOWS:
        return False
    window = system.user.GetForegroundWindow()
    if not window or system.owner(window) in ("explorer", "searchhost", "startmenuexperiencehost", "shellexperiencehost"):
        return False
    x, y, wide, high = system.rect(window)
    a, b, c, d = screen
    return not system.user.GetWindowLongW(window, -16) & 0x00C00000 and x <= a and y <= b and x + wide >= a + c and y + high >= b + d


def top(widget):
    """Поверх всех окон, не забирая фокус."""
    if WINDOWS:
        from ctypes import wintypes
        system.user.SetWindowPos(wintypes.HWND(int(widget.winId())), wintypes.HWND(-1), 0, 0, 0, 0, 0x0013 | 0x0040)


def round_corners(widget):
    """Windows 11 сама скругляет углы окна."""
    if WINDOWS:
        kind = ctypes.c_int(2)
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(ctypes.c_void_p(int(widget.winId())), 33, ctypes.byref(kind), 4)


class Live:
    """Живая миниатюра чужого окна внутри нашего: рисует сама Windows, мы только говорим где."""

    def __init__(self, host, window):
        self.handle = None
        if not WINDOWS:
            return
        self.dwm = ctypes.WinDLL("dwmapi")
        handle = ctypes.c_void_p()
        if not self.dwm.DwmRegisterThumbnail(ctypes.c_void_p(int(host.winId())), ctypes.c_void_p(window), ctypes.byref(handle)):
            self.handle = handle

    def size(self):
        got = (ctypes.c_int * 2)()
        if self.handle:
            self.dwm.DwmQueryThumbnailSourceSize(self.handle, ctypes.byref(got))
        return got[0], got[1]

    def place(self, x, y, wide, high, alpha=255):
        class Look(ctypes.Structure):
            _pack_ = 1
            _fields_ = [("flags", ctypes.c_uint32), ("to", ctypes.c_int * 4), ("source", ctypes.c_int * 4), ("alpha", ctypes.c_ubyte), ("seen", ctypes.c_int), ("inner", ctypes.c_int)]
        if self.handle:
            look = Look(0x1 | 0x4 | 0x8 | 0x10, (x, y, x + wide, y + high), (0, 0, 0, 0), alpha, 1, 1)
            self.dwm.DwmUpdateThumbnailProperties(self.handle, ctypes.byref(look))

    def drop(self):
        if self.handle:
            self.dwm.DwmUnregisterThumbnail(self.handle)
            self.handle = None


class Room:
    """Место у края экрана: развёрнутые окна не заходят под док, как под панель задач."""

    def __init__(self):
        self.window, self.kept = None, None

    def data(self):
        from ctypes import wintypes

        class Data(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("window", wintypes.HWND), ("message", wintypes.UINT), ("edge", wintypes.UINT), ("rect", wintypes.RECT), ("param", wintypes.LPARAM)]
        one = Data()
        one.size, one.window = ctypes.sizeof(one), self.window
        call = ctypes.WinDLL("shell32").SHAppBarMessage
        call.argtypes, call.restype = [wintypes.DWORD, ctypes.POINTER(Data)], ctypes.c_size_t
        return one, call

    def take(self, widget, pos, screen, deep):
        """screen и deep — в настоящих точках экрана."""
        if not WINDOWS:
            return
        asked = pos, screen, deep
        if asked == self.kept:
            return
        if self.window is None:
            self.window = int(widget.winId())
            one, call = self.data()
            one.message = 0x8000 + 77
            call(0, ctypes.byref(one))
        one, call = self.data()
        x, y, wide, high = screen
        one.edge = {"l": 0, "r": 2, "b": 3}[pos]
        one.rect.left, one.rect.top, one.rect.right, one.rect.bottom = {"l": (x, y, x + deep, y + high), "r": (x + wide - deep, y, x + wide, y + high), "b": (x, y + high - deep, x + wide, y + high)}[pos]
        call(3, ctypes.byref(one))
        self.kept = asked

    def give(self):
        if self.window is not None and WINDOWS:
            one, call = self.data()
            call(1, ctypes.byref(one))
        self.window, self.kept = None, None


class Meter:
    """Громкость того, что сейчас звучит в колонках: 0…1. По ней прыгают полоски блока «Музыка»."""

    def __init__(self):
        self.thing = None

    def now(self):
        if not WINDOWS:
            return 0.0
        if self.thing is None:
            self.thing = self.open() or False
        if not self.thing:
            return 0.0
        got = ctypes.c_float()
        return 0.0 if system.method(self.thing, 3, ctypes.POINTER(ctypes.c_float))(ctypes.byref(got)) else float(got.value)

    @staticmethod
    def open():
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, 0)
        maker, device, meter = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(system.Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1, ctypes.byref(system.Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(maker)):
            return None
        try:
            if system.method(maker, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(0, 1, ctypes.byref(device)) or not device:
                return None
            try:
                failed = system.method(device, 3, ctypes.POINTER(system.Guid), ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                    ctypes.byref(system.Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")), 7, None, ctypes.byref(meter))
                return None if failed else meter
            finally:
                system.method(device, 2)()
        finally:
            system.method(maker, 2)()


def bin_full():
    """Есть ли что-нибудь в корзине."""
    if not WINDOWS:
        return False

    class Info(ctypes.Structure):
        _pack_ = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 4
        _fields_ = [("size", ctypes.c_uint32), ("bytes", ctypes.c_int64), ("count", ctypes.c_int64)]
    info = Info()
    info.size = ctypes.sizeof(info)
    return not ctypes.WinDLL("shell32").SHQueryRecycleBinW(None, ctypes.byref(info)) and info.count > 0
