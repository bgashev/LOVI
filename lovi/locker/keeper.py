"""Запирает открытое обратно: по времени, когда закрыли LOVI, заблокировали экран или перезагрузились.

Это отдельный маленький процесс (main.py --locker-keeper), поэтому «Снять задачу» на LOVI открытое
открытым не оставляет: сторож видит, что LOVI не стало, и запирает. Если убить и его, при следующем
входе в систему он поднимется из RunOnce, а LOVI при запуске доберёт всё сама. PIN не нужен."""
import contextlib
import os
import subprocess
import sys
import threading
import time

from .. import roles
from . import store
from .vault import Refused

RUN_ONCE = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"
_alive = None       # пока LOVI жива, держит замок locker/alive


def _path(vault, name):
    return os.path.join(vault.folder, name)


def free(vault, name):
    """Никто не держит замок name (значит, его хозяина нет в живых)."""
    try:
        with store.guard_file(_path(vault, name), wait=False):
            return True
    except Refused:
        return False


def hold_alive(vault):
    global _alive
    if _alive is not None:
        return
    for _ in range(10):
        holder = store.guard_file(_path(vault, "alive"), wait=False)
        try:
            holder.__enter__()
            _alive = holder
            return
        except Refused:
            time.sleep(.3)


def command():
    return roles.command("locker", "--locker-keeper")


def spawn():
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        subprocess.Popen(command(), env=env, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=0x00000008 if os.name == "nt" else 0,
                         start_new_session=os.name != "nt")
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def ensure(vault):
    """Есть открытое, а сторожа нет — поднять."""
    if vault.opened() and free(vault, "keeper"):
        spawn()


def startup():
    """Зовётся при запуске LOVI, не задерживая окно."""
    vault = store.Vault()
    if not vault.items():
        return
    hold_alive(vault)

    def work():
        with contextlib.suppress(Refused, OSError):
            vault.recover()
            # сторожа нет — прошлый раз кончился сбоем или перезагрузкой: запираем всё
            if free(vault, "keeper"):
                vault.relock_all()
            ensure(vault)

    threading.Thread(target=work, daemon=True).start()


def run_once(on):
    """Если компьютер выключат с открытым, при входе сторож запустится сам."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    import winreg
    with contextlib.suppress(OSError):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_ONCE) as key:
            if on:
                winreg.SetValueEx(key, "LOVILocker", 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
            else:
                winreg.DeleteValue(key, "LOVILocker")


def screen_locked():
    """Экран Windows заблокирован (Win+L, сон). Окно «разрешить изменения» сюда не попадает."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    wts = ctypes.WinDLL("wtsapi32")
    wts.WTSQuerySessionInformationW.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD))
    wts.WTSFreeMemory.argtypes = (ctypes.c_void_p,)
    data, size = ctypes.c_void_p(), wintypes.DWORD()
    if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, ctypes.byref(data), ctypes.byref(size)):
        return False
    try:
        # WTSINFOEXW: Level, затем с 8-го байта номер сеанса, состояние и признак замка (0 — заперт)
        return size.value >= 20 and ctypes.c_int.from_address(data.value + 16).value == 0
    finally:
        wts.WTSFreeMemory(data)


def notify(text):
    with contextlib.suppress(Exception):
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            title, answer = "LOVI Locker", wintypes.DWORD()
            ctypes.WinDLL("wtsapi32").WTSSendMessageW(None, 0xFFFFFFFF, title, len(title) * 2, text, len(text) * 2,
                                                      0x40, 20, ctypes.byref(answer), False)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", "on run a", "-e", "display notification (item 1 of a) with title \"LOVI Locker\"",
                            "-e", "end run", text], timeout=10)


def step(vault, told):
    """Один обход. False — открытого больше нет."""
    opened = vault.opened()
    if not opened:
        return False
    gone, locked = free(vault, "alive"), screen_locked()
    troubles = vault.relock_all(lambda record: locked or (gone and record.get("tied", True)))
    for words in troubles:
        if words not in told:           # «закрой файл» говорим один раз, а пробуем дальше
            told.add(words)
            notify(words)
    return bool(vault.opened())


def main():
    vault = store.Vault()
    try:
        with store.guard_file(_path(vault, "keeper"), wait=False):
            told = set()
            run_once(True)
            while True:
                try:
                    if not step(vault, told):
                        break
                except (Refused, OSError):
                    pass
                time.sleep(1.5)
            run_once(False)
    except Refused:
        pass        # сторож уже есть
    return 0
