"""Что лежит на рабочем столе: где значки и не закрыт ли персонаж чужим окном. Имена файлов не читаем: нужны только места."""
import ctypes
import re
import sys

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


FINDER = 'tell application "Finder" to get desktop position of every item of desktop'


def pairs(said):
    """Ответ Finder «12, 34, 56, 78» → места значков 64×64 (Finder отдаёт середину)."""
    v = [int(n) for n in re.findall(r"-?\d+", said)][:2 * MOST]
    return [(x - 32, y - 32, 64, 64) for x, y in zip(v[::2], v[1::2]) if x > 0]


def icons():
    """Места значков. На Mac спрашиваем Finder: система один раз попросит разрешение."""
    try:
        if WINDOWS:
            return windows_icons()
        if MAC:
            from ..hotkey import system
            return pairs(system.script(FINDER))
    except Exception:
        pass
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
