"""Разговор со службой замка на программы (installer/guard/LockerGuard.cs). Только Windows.

Служба отвечает по именованному каналу: строка JSON туда, строка обратно. Прежде чем послать PIN,
проверяем, что на том конце и правда служба: программы человека не живут в нулевом сеансе."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from .vault import Refused

PIPE = r"\\.\pipe\LOVILockerGuard"
USER_KEY = r"SOFTWARE\LOVI\Locker"


def supported():
    return sys.platform == "win32"


def program():
    """LockerGuard.exe рядом с LOVI.exe (в сборке) — его и ставим службой."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.environ.get("LOVI_GUARD_DIR", "")
    path = os.path.join(base, "LockerGuard.exe")
    return path if os.path.isfile(path) else None


def installed():
    if not supported():
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\LOVILockerGuard"))
        return True
    except OSError:
        return False


def _connect(wait):
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k.GetNamedPipeServerProcessId.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG))
    k.ProcessIdToSessionId.argtypes = (wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    until = time.monotonic() + wait
    while True:
        # читать и писать данные, без права создавать свой канал с тем же именем; сервер не может нас подменить
        handle = k.CreateFileW(PIPE, 0x80000000 | 0x0002, 0, None, 3, 0x00100000 | 0x00010000, None)
        if handle != wintypes.HANDLE(-1).value:
            break
        if time.monotonic() > until:
            raise Refused("Служба замка не отвечает")
        time.sleep(.1)
    server, session = wintypes.ULONG(), wintypes.DWORD(1)
    if not (k.GetNamedPipeServerProcessId(handle, ctypes.byref(server))
            and k.ProcessIdToSessionId(server.value, ctypes.byref(session)) and session.value == 0):
        k.CloseHandle(handle)
        raise Refused("Под именем службы замка отвечает чужая программа: PIN ей не отдаю")
    return msvcrt.open_osfhandle(handle, os.O_BINARY)


def ask(do, wait=3.0, **words):
    """Ответ службы или Refused с её причиной."""
    if not supported():
        raise Refused("Замок на программы есть только в Windows")
    pipe = _connect(wait)
    try:
        os.write(pipe, (json.dumps(dict(words, do=do), ensure_ascii=False) + "\n").encode("utf-8"))
        line = bytearray()
        while not line.endswith(b"\n"):
            block = os.read(pipe, 65536)
            if not block:
                break
            line += block
    except OSError:
        raise Refused("Связь со службой замка оборвалась") from None
    finally:
        os.close(pipe)
    try:
        reply = json.loads(line)
    except ValueError:
        raise Refused("Служба замка ответила непонятно") from None
    if not reply.get("ok"):
        raise Refused(reply.get("why") or "Служба замка отказала")
    return reply


def remember_app():
    """Привратнику надо знать, где LOVI, чтобы показать окно PIN."""
    if not supported() or not getattr(sys, "frozen", False):
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, USER_KEY) as key:
        winreg.SetValueEx(key, "App", 0, winreg.REG_SZ, sys.executable)


def _elevated(path, verb, words):
    """Запустить службу-установщик с правами администратора (одно окно Windows) и дождаться."""
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("mask", wintypes.ULONG), ("window", wintypes.HWND), ("verb", wintypes.LPCWSTR),
                    ("file", wintypes.LPCWSTR), ("parameters", wintypes.LPCWSTR), ("folder", wintypes.LPCWSTR),
                    ("show", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("list", ctypes.c_void_p),
                    ("kind", wintypes.LPCWSTR), ("key", wintypes.HKEY), ("hot", wintypes.DWORD),
                    ("icon", wintypes.HANDLE), ("process", wintypes.HANDLE)]

    handle, temp = tempfile.mkstemp(prefix="lovi-locker-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(words, out)
        info = Info(size=ctypes.sizeof(Info), mask=0x40, verb="runas", file=path,
                    parameters=subprocess.list2cmdline([verb, temp]), show=0)
        if not ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteExW(ctypes.byref(info)):
            raise Refused("Без разрешения администратора защиту программ не включить")
        k = ctypes.WinDLL("kernel32")
        k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        k.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        k.CloseHandle.argtypes = (wintypes.HANDLE,)
        k.WaitForSingleObject(info.process, 60000)
        code = wintypes.DWORD(1)
        k.GetExitCodeProcess(info.process, ctypes.byref(code))
        k.CloseHandle(info.process)
        if code.value:
            raise Refused("Не получилось: проверь PIN и попробуй ещё раз" if verb == "uninstall"
                          else "Служба замка не установилась")
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def install(pin, code=None):
    """Поставить службу и задать ей PIN. code — отпечаток кода восстановления из Keys.guard_code().
    Вызывать не из потока окна."""
    path = program()
    if not path:
        raise Refused("В этой сборке нет службы замка")
    remember_app()
    words = {"new": pin, "codesalt": (code or {}).get("salt", ""), "codehash": (code or {}).get("hash", "")}
    _elevated(path, "install", words)
    state = ask("list", wait=15)
    if not state["pin"]:
        ask("set", **words)
    else:
        ask("check", pin=pin)          # служба осталась от прошлого раза: PIN должен совпасть


def uninstall(pin="", code=""):
    path = program() or os.path.join(os.environ.get("ProgramFiles", ""), "LOVI Locker", "LockerGuard.exe")
    if not os.path.isfile(path):
        raise Refused("Служба замка не найдена")
    _elevated(path, "uninstall", {"pin": pin, "code": code})


def launch(command, folder):
    """Открыть программу той самой строкой, которой её пытались запустить."""
    where = folder if folder and os.path.isdir(folder) else None
    subprocess.Popen(command, cwd=where, close_fds=True,
                     env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
