"""Открытые сейчас программы с окнами и вежливая просьба закрыться. Только Windows."""
import os
import sys


def _each():
    """(окно, номер процесса, путь программы) для каждого видимого окна с названием."""
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL("user32")
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    user.IsWindowVisible.argtypes = user.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def look(window, _):
        if user.IsWindowVisible(window) and user.GetWindowTextLengthW(window):
            number = wintypes.DWORD()
            user.GetWindowThreadProcessId(window, ctypes.byref(number))
            handle = k.OpenProcess(0x1000, False, number.value)
            if handle:
                name, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
                if k.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
                    found.append((window, number.value, name.value))
                k.CloseHandle(handle)
        return True

    user.EnumWindows(proc(look), 0)
    return found


def programs():
    """[(путь, имя)] открытых программ, кроме системных и самой LOVI."""
    if sys.platform != "win32":
        return []
    system = os.path.normcase(os.environ.get("WINDIR", r"C:\Windows"))
    seen = {}
    for _window, _number, path in _each():
        leaf = os.path.basename(path).lower()
        if os.path.normcase(path).startswith(system) or leaf.startswith(("lovi", "python")) or path in seen:
            continue
        name = os.path.splitext(os.path.basename(path))[0]
        seen[path] = name[:1].upper() + name[1:]
    return sorted(seen.items(), key=lambda item: item[1].lower())


def close(path):
    """WM_CLOSE всем окнам программы: она сама спросит про несохранённое."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    post = ctypes.WinDLL("user32").PostMessageW
    post.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    for window, _number, found in _each():
        if os.path.normcase(found) == os.path.normcase(path):
            post(window, 0x0010, 0, 0)
