"""LOVI Camera: телефон как настоящая веб-камера Windows.

Камера — наша библиотека DirectShow (installer/camera), записанная в реестр текущего пользователя: прав администратора и
драйвера ядра не нужно. Сюда LOVI кладёт кадры в общую память, а Zoom, браузеры, OBS и Discord читают их как с камеры.
Разбор памяти — installer/camera/shared.h."""
import hashlib
import mmap
import shutil
import struct
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from .. import journal, store

NAME = "LOVI Camera"
CLSID = "{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}"
VIDEO_INPUTS = "{860BB310-5D01-11d0-BD3B-00A0C911CE86}"        # список видеоустройств DirectShow
MAGIC, HEAD = 0x4D41434C, 32
PIXELS = 1920 * 1080 * 3
SIZE = HEAD + PIXELS
MEMORY = "Local\\LOVICamera1"
HERE = Path(__file__).parent


def supported():
    return sys.platform == "win32"


def keys():
    """Что записать в реестр (под HKCU): путь → значения."""
    return (rf"Software\Classes\CLSID\{CLSID}", rf"Software\Classes\CLSID\{VIDEO_INPUTS}\Instance\{CLSID}")


def library(bits):
    """Копия камеры в папке LOVI: программы держат файл открытым, и обновлению это не должно мешать."""
    source = HERE / f"lovicam{bits}.dll"
    digest = hashlib.sha1(source.read_bytes()).hexdigest()[:8]
    target = store.data_dir() / "camera" / f"lovicam{bits}-{digest}.dll"
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return target


def install():
    import winreg
    own, listed = keys()
    for bits, view in ((64, winreg.KEY_WOW64_64KEY), (32, winreg.KEY_WOW64_32KEY)):
        path = str(library(bits))
        access = winreg.KEY_WRITE | view
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, own, 0, access) as key:
            winreg.SetValueEx(key, None, 0, winreg.REG_SZ, NAME)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, own + r"\InprocServer32", 0, access) as key:
            winreg.SetValueEx(key, None, 0, winreg.REG_SZ, path)
            winreg.SetValueEx(key, "ThreadingModel", 0, winreg.REG_SZ, "Both")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, listed, 0, access) as key:
            winreg.SetValueEx(key, "FriendlyName", 0, winreg.REG_SZ, NAME)
            winreg.SetValueEx(key, "CLSID", 0, winreg.REG_SZ, CLSID)


def remove():
    import winreg
    own, listed = keys()
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        for path in (listed, own + r"\InprocServer32", own):
            try:
                winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, path, view, 0)
            except OSError:
                pass                                    # и так нет


def installed():
    if not supported():
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, keys()[1], 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
        return True
    except OSError:
        return False


class Feed:
    """Пишет кадры в общую память. buffer подменяют только тесты."""

    def __init__(self, buffer=None):
        self.memory = buffer if buffer is not None else mmap.mmap(-1, SIZE, tagname=MEMORY)
        self.number = 0

    def send(self, image: QImage):
        if image.isNull():
            return
        if image.width() * image.height() * 3 > PIXELS or max(image.width(), image.height()) > 1920:
            image = image.scaled(1920, 1080, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        image = image.convertToFormat(QImage.Format_BGR888)
        wide, high = image.width(), image.height()
        line, step = wide * 3, image.bytesPerLine()
        data = image.constBits()
        if step != line:
            data = b"".join(data[y * step:y * step + line] for y in range(high))
        tick = int(time.monotonic() * 1000) & 0xFFFFFFFF           # на Windows это и есть GetTickCount
        if sys.platform == "win32":
            import ctypes
            tick = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        self.number = (self.number + 2) & 0xFFFFFFFE
        self.memory[12:16] = struct.pack("<I", self.number | 1)     # нечётный: кадр пишется, не читать
        self.memory[HEAD:HEAD + line * high] = data
        self.memory[0:32] = struct.pack("<8I", MAGIC, wide, high, self.number | 1, tick, 0, 0, 0)
        self.memory[12:16] = struct.pack("<I", self.number)

    def close(self):
        if hasattr(self.memory, "close"):
            self.memory.close()


def open_feed():
    if not installed():
        return None
    try:
        install()                       # после обновления LOVI в реестре должен быть путь к свежей библиотеке
        return Feed()
    except (OSError, ValueError):
        journal.note()
        return None
