"""Что доку нужно от Windows: какие окна открыты, живые миниатюры, место у края экрана, громкость звука."""
import ctypes
import os
import re
import sys
import uuid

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


class _About(ctypes.Structure):
    """SHFILEINFOW."""
    _fields_ = [("icon", ctypes.c_void_p), ("index", ctypes.c_int), ("traits", ctypes.c_uint32), ("name", ctypes.c_wchar * 260), ("kind", ctypes.c_wchar * 80)]


class _Sheet(ctypes.Structure):
    """BITMAPINFOHEADER."""
    _fields_ = [("size", ctypes.c_uint32), ("wide", ctypes.c_int32), ("high", ctypes.c_int32), ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("pack", ctypes.c_uint32),
                ("bytes", ctypes.c_uint32), ("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("used", ctypes.c_uint32), ("vital", ctypes.c_uint32)]


def file_icon(path, side=256):
    """Значок файла картинкой side×side или None. Можно звать из любого потока: окно программы в это время живёт."""
    import numpy as np
    from PySide6.QtGui import QImage
    void, num = ctypes.c_void_p, ctypes.c_int
    shell, lists, user, gdi = ctypes.WinDLL("shell32"), ctypes.WinDLL("comctl32"), ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    about, room = _About(), void()
    shell.SHGetFileInfoW.argtypes, shell.SHGetFileInfoW.restype = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(_About), ctypes.c_uint, ctypes.c_uint], ctypes.c_size_t
    if not shell.SHGetFileInfoW(path, 0, ctypes.byref(about), ctypes.sizeof(about), 0x4000):              # номер в общем списке значков
        return None
    kind = (ctypes.c_ubyte * 16)(*uuid.UUID("46EB5926-582E-4017-9FDF-E8998DAA0950").bytes_le)       # IImageList
    if shell.SHGetImageList(4, ctypes.byref(kind), ctypes.byref(room)) or not room:                        # 4 — самый крупный, 256
        return None
    lists.ImageList_GetIcon.argtypes, lists.ImageList_GetIcon.restype = [void, num, ctypes.c_uint], void
    icon = lists.ImageList_GetIcon(room, about.index & 0xFFFFFF, 1)
    if not icon:
        return None
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [void], void
    gdi.CreateDIBSection.argtypes, gdi.CreateDIBSection.restype = [void, void, ctypes.c_uint, ctypes.POINTER(void), void, ctypes.c_uint32], void
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [void, void], void
    gdi.DeleteObject.argtypes = gdi.DeleteDC.argtypes = user.DestroyIcon.argtypes = [void]
    user.DrawIconEx.argtypes = [void, num, num, void, num, num, ctypes.c_uint, void, ctypes.c_uint]
    desk, bits = gdi.CreateCompatibleDC(None), void()
    head = _Sheet(size=ctypes.sizeof(_Sheet), wide=side, high=-side, planes=1, bits=32)
    page = gdi.CreateDIBSection(desk, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
    try:
        if not page or not bits:
            return None
        old = gdi.SelectObject(desk, page)

        def draw(how):
            ctypes.memset(bits, 0, side * side * 4)
            user.DrawIconEx(desk, 0, 0, icon, side, side, 0, None, how)
            gdi.GdiFlush()
            return np.frombuffer(ctypes.string_at(bits, side * side * 4), np.uint8).reshape(side, side, 4).copy()
        dots = draw(3)
        if not dots[..., 3].any():                                  # старый значок без прозрачности: берём его маску
            dots[..., 3] = np.where(draw(1)[..., 0] > 127, 0, 255)
            dots[dots[..., 3] == 0] = 0
        gdi.SelectObject(desk, old)
        return QImage(dots.tobytes(), side, side, side * 4, QImage.Format_ARGB32_Premultiplied).copy() if dots[..., 3].any() else None
    finally:
        if page:
            gdi.DeleteObject(page)
        gdi.DeleteDC(desk)
        user.DestroyIcon(icon)


def quiet_com():
    """Потоку, который спрашивает у Проводника, нужен свой COM."""
    if WINDOWS:
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)


def panel(screen, top=False):
    """Сколько точек снизу (top — сверху) этого экрана занимает панель задач Windows. 0 — её нет, спрятана или прячется сама."""
    if not WINDOWS:
        return 0
    from . import keeper
    try:
        area, k = screen.geometry(), screen.devicePixelRatio()
        low, left, right = area.top() if top else area.top() + area.height() * k, area.left(), area.left() + area.width() * k
        if keeper.state() == 1:
            return 0
        for window in keeper.bars():
            x, y, wide, high = system.rect(window)
            if system.user.IsWindowVisible(window) and wide > high and left - 4 <= x < right and abs(y + (0 if top else high) - low) < 4:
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


def sight(front, windows, screen):
    """Что сейчас на этом экране: desk — рабочий стол, window — только обычные окна, big — где-то есть развёрнутое на весь экран, full — впереди фильм или игра.

    front — что впереди: "desk", "shell" (панель задач, «Пуск», сам док) или "". windows — [(x, y, ширина, высота, развёрнуто, с рамкой)] сверху вниз, без свёрнутых."""
    if front == "desk":
        return "desk"
    a, b, c, d = screen
    found = "desk"
    for x, y, wide, high, zoomed, framed in windows:
        over = max(0, min(x + wide, a + c) - max(x, a)) * max(0, min(y + high, b + d) - max(y, b))
        if over < min(wide * high, c * d) * .4 or wide < 60 or high < 60:       # на другом мониторе или пустышка
            continue
        covers = x <= a and y <= b and x + wide >= a + c and y + high >= b + d
        if zoomed or covers:     # развёрнутое считается, даже если лежит под другими окнами
            return "full" if found == "desk" and not zoomed and not framed else "big"
        found = "window"
    return found


def look(screen, tops):
    """То же для настоящего экрана. tops — номера окон сверху вниз. None — впереди наша мелочь или «Пуск»: оставить как было."""
    if not WINDOWS:
        return None
    user = system.user
    front = user.GetForegroundWindow()
    name = ctypes.create_unicode_buffer(64)
    user.GetClassNameW(front, name, 64)
    if not front or name.value in ("Progman", "WorkerW"):
        return "desk" if front else None
    style = user.GetWindowLongW(front, -20)
    if name.value.startswith(("Shell_", "Windows.UI.Core", "XamlExplorer", "TaskSwitcher", "MultitaskingView")) or style & 0x80 and system.owner(front) in ("", *QUIET) or style & 0x08000000:
        return None
    rows = []
    for window in dict.fromkeys((int(front), *tops)):
        if user.IsWindow(window) and user.IsWindowVisible(window) and not user.IsIconic(window):
            rows.append((*system.rect(window), bool(user.IsZoomed(window)), bool(user.GetWindowLongW(window, -16) & 0x00C00000)))
    return sight("", rows, screen)


def low(widget):
    """Под все окна: док виден там, где его ничто не закрывает."""
    if WINDOWS:
        from ctypes import wintypes
        own = wintypes.HWND(int(widget.winId()))
        for place in (-2, 1):
            system.user.SetWindowPos(own, wintypes.HWND(place), 0, 0, 0, 0, 0x0013)


def under_hand(widget):
    """Под мышью сам док, а не окно поверх него."""
    if not WINDOWS:
        return True
    from ctypes import wintypes
    spot = wintypes.POINT()
    system.user.GetCursorPos(ctypes.byref(spot))
    call = ctypes.WinDLL("user32").WindowFromPoint
    call.argtypes, call.restype = [wintypes.POINT], wintypes.HWND
    return call(spot) == int(widget.winId())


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
        one.edge = {"l": 0, "t": 1, "r": 2, "b": 3}[pos]
        one.rect.left, one.rect.top, one.rect.right, one.rect.bottom = {"l": (x, y, x + deep, y + high), "r": (x + wide - deep, y, x + wide, y + high), "t": (x, y, x + wide, y + deep), "b": (x, y + high - deep, x + wide, y + high)}[pos]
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
