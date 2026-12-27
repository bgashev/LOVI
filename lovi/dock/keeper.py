"""Сторож панели задач. Прячем её только вместе с отдельным маленьким процессом: упадёт LOVI — он вернёт панель на место."""
import ctypes
import os
import subprocess
import sys
import time

WINDOWS = sys.platform == "win32"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NAMES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")


def bars():
    """Окна панели задач на всех мониторах."""
    from ctypes import wintypes
    user, found = ctypes.WinDLL("user32"), []
    user.FindWindowExW.restype = wintypes.HWND
    user.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    for name in NAMES:
        window = None
        for _ in range(12):
            window = user.FindWindowExW(None, window, name, None)
            if not window:
                break
            found.append(window)
    return found


def state(new=None):
    """Состояние панели: 1 — прячется сама. С new — поставить."""
    from ctypes import wintypes

    class Data(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("window", wintypes.HWND), ("message", wintypes.UINT), ("edge", wintypes.UINT), ("rect", wintypes.RECT), ("param", wintypes.LPARAM)]
    data = Data()
    data.size = ctypes.sizeof(data)
    data.window = (bars() or [None])[0]
    call = ctypes.WinDLL("shell32").SHAppBarMessage
    call.argtypes, call.restype = [wintypes.DWORD, ctypes.POINTER(Data)], ctypes.c_size_t
    if new is None:
        return int(call(4, ctypes.byref(data)))
    data.param = new
    call(10, ctypes.byref(data))
    return new


def show(on, was=0):
    """Показать или спрятать панель. Спрятанная ещё и переводится в «прятать автоматически», чтобы окна заняли её место."""
    from ctypes import wintypes
    user = ctypes.WinDLL("user32")
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    if on or state() != 1:                      # лишний раз не трогаем: на каждую смену Проводник показывает панель заново
        state(was if on else 1)
    for window in bars():
        user.ShowWindow(window, 8 if on else 0)


def seen():
    from ctypes import wintypes
    user = ctypes.WinDLL("user32")
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    return any(user.IsWindowVisible(w) for w in bars())


def post(was):
    """Поставить сторожа за этой программой."""
    from .. import roles
    return subprocess.Popen(roles.command("dock", "--dock-keeper", str(os.getpid()), str(was)), creationflags=HIDDEN | 0x00000008 if WINDOWS else 0, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def mark():
    from .. import store
    return store.data_dir() / "dock.handover"


def hand(pid):
    """Программа pid уходит и отдаёт док другой копии: её сторожу пока ничего не возвращать."""
    try:
        mark().write_text(str(pid), encoding="utf-8")
    except OSError:
        pass


def passed(pid, patience=15.0):
    """Был ли это переезд, и жив ли преемник."""
    try:
        if mark().read_text(encoding="utf-8").strip() != str(pid):
            return False
        mark().unlink()
    except OSError:
        return False
    from .. import background
    until = time.monotonic() + patience
    while not background.anyone():
        if time.monotonic() > until:
            return False
        time.sleep(.2)
    return True


def watch(pid, was):
    """Ждать конца программы и вернуть панель. Выполняется в отдельном процессе."""
    if not WINDOWS:
        return 0
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    handle = kernel.OpenProcess(0x00100000, False, pid)
    if handle:
        kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
    if passed(pid):
        return 0
    if not seen() or state() != was:            # Проводник мог показать её сам, но «прятать автоматически» осталось бы
        show(True, was)
    return 0
