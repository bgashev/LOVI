"""Что лежит на рабочем столе: где значки и не закрыт ли персонаж чужим окном. Имена файлов не читаем: нужны места, а для силача размер и картинка значка."""
import ctypes
import re
import subprocess
import sys
from .. import journal

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
MOST = 200                      # больше значков всё равно не обойти

if WINDOWS:
    from ctypes import wintypes
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    HWND, LONG = wintypes.HWND, wintypes.LONG

    class Rect(ctypes.Structure):
        _fields_ = [(n, LONG) for n in ("left", "top", "right", "bottom")]

    user.FindWindowW.restype = user.FindWindowExW.restype = user.WindowFromPoint.restype = user.GetAncestor.restype = user.GetForegroundWindow.restype = HWND
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowExW.argtypes = [HWND, HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.IsWindowVisible.argtypes = user.IsZoomed.argtypes = [HWND]
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.GetAncestor.argtypes = [HWND, wintypes.UINT]
    user.GetClassNameW.argtypes = [HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(wintypes.DWORD)]
    user.SendMessageTimeoutW.argtypes = [HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    user.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    user.MapWindowPoints.argtypes = [HWND, HWND, ctypes.POINTER(Rect), wintypes.UINT]
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    kernel.VirtualAllocEx.argtypes, kernel.VirtualAllocEx.restype = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD], ctypes.c_void_p
    kernel.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    kernel.WriteProcessMemory.argtypes = kernel.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    user.GetAsyncKeyState.restype = ctypes.c_short
    user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user.GetWindowLongW.argtypes, user.SetWindowLongW.argtypes = [HWND, ctypes.c_int], [HWND, ctypes.c_int, LONG]
    user.GetWindowLongW.restype = user.SetWindowLongW.restype = LONG


def ask(window, message, a=0, b=None):
    """Спросить чужое окно; завис Проводник — не ждём."""
    out = ctypes.c_size_t()
    if not user.SendMessageTimeoutW(window, message, a, b, 2, 200, ctypes.byref(out)):
        raise OSError("рабочий стол не отвечает")
    return out.value


def icon_list():
    """Список значков рабочего стола. С живыми обоями он лежит в другом окне."""
    view, behind = user.FindWindowExW(user.FindWindowW("Progman", None), None, "SHELLDLL_DefView", None), None
    while not view:
        behind = user.FindWindowExW(None, behind, "WorkerW", None)
        if not behind:
            return None
        view = user.FindWindowExW(behind, None, "SHELLDLL_DefView", None)
    return user.FindWindowExW(view, None, "SysListView32", None)


def windows_icons():
    """[(x, y, w, h)] в точках экрана. Место под ответ приходится занимать в памяти Проводника."""
    view = icon_list()
    if not view or not user.IsWindowVisible(view):
        return []
    count = min(MOST, ask(view, 0x1004))                                # LVM_GETITEMCOUNT
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(view, ctypes.byref(pid))
    process = kernel.OpenProcess(0x0038, False, pid.value)              # память: занять, читать, писать
    if not process:
        return []
    size, found, place = ctypes.sizeof(Rect), [], None
    try:
        place = kernel.VirtualAllocEx(process, None, size, 0x3000, 0x04)
        if not place:
            return []
        for n in range(count):
            box = Rect(1, 0, 0, 0)                                      # LVIR_ICON: сам значок, без подписи
            if not kernel.WriteProcessMemory(process, place, ctypes.byref(box), size, None) or not ask(view, 0x100E, n, place):
                continue
            if kernel.ReadProcessMemory(process, place, ctypes.byref(box), size, None):
                user.MapWindowPoints(view, None, ctypes.byref(box), 2)
                found.append((box.left, box.top, box.right - box.left, box.bottom - box.top))
    finally:
        if place:
            kernel.VirtualFreeEx(process, place, 0, 0x8000)
        kernel.CloseHandle(process)
    return found


class Item(ctypes.Structure):
    """LVITEMW: одна ячейка списка."""
    _fields_ = [("mask", ctypes.c_uint), ("row", ctypes.c_int), ("column", ctypes.c_int), ("state", ctypes.c_uint), ("states", ctypes.c_uint),
                ("text", ctypes.c_void_p), ("room", ctypes.c_int), ("image", ctypes.c_int), ("param", ctypes.c_ssize_t), ("indent", ctypes.c_int),
                ("group", ctypes.c_int), ("columns", ctypes.c_uint), ("order", ctypes.c_void_p), ("formats", ctypes.c_void_p), ("which", ctypes.c_int)]


UNITS = (("к", 2 ** 10), ("k", 2 ** 10), ("м", 2 ** 20), ("m", 2 ** 20), ("г", 2 ** 30), ("g", 2 ** 30), ("т", 2 ** 40), ("t", 2 ** 40))


def weight(words):
    """«1 234 КБ» → байты. 0 — у папок размера нет, None — это не размер."""
    words = re.sub(r"[\s\u00a0\u202f]", "", words).lower()
    if not words:
        return 0
    found = re.fullmatch(r"(\d[\d.,]*)(байт\w*|bytes?|б|b|[кkмmгgтt][бb])", words)
    if not found:
        return None
    number, unit = found.groups()
    times = next((n for sign, n in UNITS if unit[0] == sign), 1)
    if times == 2 ** 10 or times == 1:                                  # в килобайтах точка и запятая — это тысячи
        return int(re.sub(r"\D", "", number)) * times
    return int(float(number.replace(",", ".") if number.count(",") + number.count(".") == 1 else re.sub(r"\D", "", number)) * times)


def windows_weight(row):
    """Размер файла из столбца «Размер». Другие столбцы, в том числе имя, не читаем."""
    view = icon_list()
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(view, ctypes.byref(pid))
    process = kernel.OpenProcess(0x0038, False, pid.value) if view else None
    if not process:
        return None
    head, room, place = ctypes.sizeof(Item), 64, None
    try:
        place = kernel.VirtualAllocEx(process, None, head + room * 2, 0x3000, 0x04)
        if not place:
            return None
        one, words = Item(mask=1, row=row, column=1, text=place + head, room=room), ctypes.create_unicode_buffer(room)
        blank = ctypes.create_unicode_buffer("?", room)                 # не ответил — останется вопрос, а не «папка»
        if not (kernel.WriteProcessMemory(process, place, ctypes.byref(one), head, None) and kernel.WriteProcessMemory(process, place + head, blank, room * 2, None)):
            return None
        ask(view, 0x1073, row, place)                                   # LVM_GETITEMTEXTW
        return weight(words.value) if kernel.ReadProcessMemory(process, place + head, words, room * 2, None) else None
    finally:
        if place:
            kernel.VirtualFreeEx(process, place, 0, 0x8000)
        kernel.CloseHandle(process)


WEIGHTS = 'tell application "Finder" to get size of every item of desktop'


def heavy(said, row, count):
    """Ответ Finder «123, missing value, 4.5E+6» → размер одного значка."""
    parts = [one.strip() for one in said.split(", ")]
    if len(parts) != count:
        return None
    try:
        return int(float(parts[row].replace(",", ".")))
    except ValueError:
        return 0 if parts[row] == "missing value" else None


def size_of(row, count):
    """Размер файла под значком по его номеру или None. Имя и содержимое не нужны и не читаются."""
    try:
        if WINDOWS:
            return windows_weight(row)
        if MAC:
            from ..hotkey import system
            return heavy(system.script(WEIGHTS), row, count)
    except Exception:
        journal.note()
    return None


# --- мышь тащит значок -----------------------------------------------------------
_mac = []


def pressed():
    """Нажата ли главная кнопка мыши где угодно на экране."""
    try:
        if WINDOWS:
            return bool(user.GetAsyncKeyState(2 if user.GetSystemMetrics(23) else 1) & 0x8000)
        if MAC:
            if not _mac:
                lib = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
                lib.CGEventSourceButtonState.argtypes, lib.CGEventSourceButtonState.restype = [ctypes.c_int32, ctypes.c_uint32], ctypes.c_bool
                _mac.append(lib)
            return bool(_mac[0].CGEventSourceButtonState(0, 0))
    except Exception:
        journal.note()
    return False


def hand():
    """Windows: курсор в настоящих точках экрана."""
    spot = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(spot))
    return spot.x, spot.y


def glassy(widget, on):
    """Окошко пропускает мышь насквозь: иначе файл бросили бы на персонажа, а не на стол."""
    try:
        if WINDOWS:
            own = wintypes.HWND(int(widget.winId()))
            was = user.GetWindowLongW(own, -20)
            user.SetWindowLongW(own, -20, was | 0x20 if on else was & ~0x20)    # WS_EX_TRANSPARENT
        elif MAC and widget.windowHandle():
            from PySide6.QtCore import Qt
            widget.windowHandle().setFlag(Qt.WindowTransparentForInput, on)
    except Exception:
        journal.note()


def cut(shot, wall):
    """Снимок кусочка стола и те же обои без значка → (значок с прозрачным фоном, обои) или None, если обои не совпали.

    Так персонаж поднимает настоящий значок, а сам файл остаётся на месте."""
    import numpy as np
    from PySide6.QtGui import QImage
    shot = shot.convertToFormat(QImage.Format_ARGB32)
    wall = wall.scaled(shot.size()).convertToFormat(QImage.Format_ARGB32)
    w, h = shot.width(), shot.height()
    if w < 12 or h < 12:
        return None
    a, b = (np.frombuffer(one.constBits(), np.uint8).reshape(h, one.bytesPerLine() // 4, 4)[:, :w].copy() for one in (shot, wall))
    gap = np.abs(a[..., :3].astype(np.int16) - b[..., :3]).max(2)
    rim = np.concatenate((gap[:2].ravel(), gap[-2:].ravel(), gap[:, :2].ravel(), gap[:, -2:].ravel()))
    if np.percentile(rim, 80) > 14 or (gap > 40).mean() < .06:          # живые обои, другая картинка или пустое место
        return None
    from scipy import ndimage
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(gap > 22, iterations=2))      # светлое на светлом внутри значка не дырка
    soft = np.clip((gap - 8) * 12, 0, 255)
    a[..., 3] = np.where(solid, 255, np.where(ndimage.binary_dilation(solid, iterations=2), soft, 0)).astype(np.uint8)
    icon = np.ascontiguousarray(a)
    return QImage(icon.tobytes(), w, h, w * 4, QImage.Format_ARGB32).copy(), wall


FINDER = 'tell application "Finder" to get desktop position of every item of desktop'


def pairs(said):
    """Ответ Finder «12, 34, 56, 78» → места значков 64×64 (Finder отдаёт середину)."""
    v = [int(n) for n in re.findall(r"-?\d+", said)][:2 * MOST]
    return [(x - 32, y - 32, 64, 64) for x, y in zip(v[::2], v[1::2]) if x > 0]


def mac_icons():
    """Места значков по словам Finder; None — macOS не пустила (ошибка -1743). Пока висит системный вопрос, ждём ответа."""
    run = subprocess.run(["osascript", "-e", FINDER], capture_output=True, timeout=120)
    if run.returncode:
        return None if b"-1743" in run.stderr else []
    return pairs(run.stdout.decode("utf-8", "replace"))


def icons():
    """Места значков; None — на Mac нет разрешения."""
    try:
        if WINDOWS:
            return windows_icons()
        if MAC:
            return mac_icons()
    except Exception:
        journal.note()
    return []


DESKTOP = ("Progman", "WorkerW", "SHELLDLL_DefView", "SysListView32", "Shell_TrayWnd")


def class_of(window):
    word = ctypes.create_unicode_buffer(64)
    user.GetClassNameW(window, word, 64)
    return word.value


def hidden(x, y, own):
    """Windows: закрывает ли точку чужое окно. own — номер процесса LOVI."""
    if not WINDOWS:
        return False
    try:
        window = user.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        top = user.GetAncestor(window, 2) if window else None
        if not top or class_of(top) in DESKTOP:
            return False
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(top, ctypes.byref(pid))
        if pid.value == own:                            # своё: виджет или он сам — но не главное окно
            return False
        return True
    except Exception:
        return False
