"""Что помнит вход по лицу: учётная запись, зашифрованный пароль и числа лица.

Лежит в ProgramData, куда пускают только систему и администраторов; пароль запечатан средствами
Windows (DPAPI, ключ этого компьютера)."""
import base64
import ctypes
import json
import os
import sys
import time
from pathlib import Path

KEY = r"SOFTWARE\LOVI\FaceSignin"
TRIES, PAUSE = 3, 300          # столько чужих лиц подряд, потом пять минут только пароль или PIN


def data_dir() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "LOVI Face"


def home_dir() -> Path:
    return Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or r"C:\Program Files") / "LOVI Face"


def seal(data: bytes, protect: bool = True) -> bytes:
    """DPAPI с ключом компьютера: прочесть может только этот компьютер."""
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    source = ctypes.create_string_buffer(data, len(data))
    into, out = Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_char))), Blob()
    call = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    # 0x4 — ключ компьютера, 0x1 — без окон
    if not call(ctypes.byref(into), None, None, None, None, 0x4 | 0x1, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "DPAPI")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def pack(value: dict) -> str:
    return base64.b64encode(seal(json.dumps(value).encode("utf-8"))).decode("ascii")


def unpack(text: str) -> dict:
    return json.loads(seal(base64.b64decode(text), False).decode("utf-8"))


def load() -> dict:
    try:
        value = unpack((data_dir() / "face.dat").read_text(encoding="ascii"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) and value.get("user") and value.get("owner") else {}


def copy_version() -> str:
    """Версия копии LOVI, что стоит на экране входа; "" — копия старая и версию ещё не записывала."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return winreg.QueryValueEx(key, "Version")[0]
    except (ImportError, OSError):
        return ""


def stale() -> bool:
    """Обновления LOVI копию для экрана входа не трогают: у неё свои права. Отличается — пора обновить."""
    from .. import __version__
    return bool(getattr(sys, "frozen", False)) and enabled() and copy_version() != __version__


def enabled() -> bool:
    """Включён ли вход: это видно по реестру и без прав администратора."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return bool(winreg.QueryValueEx(key, "Helper")[0])
    except (ImportError, OSError):
        return False


def strict() -> bool:
    """Строгая проверка входа в Windows (по умолчанию выключена); видно без прав администратора."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return winreg.QueryValueEx(key, "Strict")[0] == "1"
    except (ImportError, OSError):
        return False


def paused(now=None) -> int:
    """Сколько секунд ещё не пускать по лицу."""
    try:
        state = json.loads((data_dir() / "tries.json").read_text(encoding="ascii"))
        return max(0, int(state.get("until", 0) - (now or time.time())))
    except (OSError, ValueError, AttributeError):
        return 0


def count(failed: bool, now=None):
    try:
        path = data_dir() / "tries.json"
        try:
            fails = int(json.loads(path.read_text(encoding="ascii")).get("fails", 0))
        except (OSError, ValueError, AttributeError):
            fails = 0
        fails = fails + 1 if failed else 0
        until = (now or time.time()) + PAUSE if fails >= TRIES else 0
        path.write_text(json.dumps({"fails": 0 if until else fails, "until": until}), encoding="ascii")
    except OSError:
        pass
