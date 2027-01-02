"""Играет ли сейчас звук. Нужно паузе «отвернулся»: клавиша плеера переключает, и без этого Visor мог бы
сам включить музыку. Windows — измеритель уровня Core Audio, Mac — «устройство занято»; ничего не записывается."""
import ctypes
import sys
from .. import journal

AVAILABLE = sys.platform in ("win32", "darwin")
HEARD = .002            # тише этого считаем тишиной
RECENT = 2.5            # пауза в песне короче этого ещё «играет»
METER = "C02216F6-8C67-4B5B-9D00-D008E73E0064"


def peak():
    """Громкость того, что сейчас идёт в динамики: 0..1."""
    if sys.platform == "darwin":
        from .. import macwin
        return 1.0 if macwin.sounding() else 0.0
    from ..hotkey import system
    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx(None, 0)
    maker, device, meter = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if ole.CoCreateInstance(ctypes.byref(system.Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1,
                                ctypes.byref(system.Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(maker)):
            return 0.0
        if system.method(maker, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(0, 1, ctypes.byref(device)):
            return 0.0
        if system.method(device, 3, ctypes.POINTER(system.Guid), ctypes.c_uint32, ctypes.c_void_p,
                         ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(system.Guid(METER)), 1, None, ctypes.byref(meter)):
            return 0.0
        value = ctypes.c_float()
        system.method(meter, 3, ctypes.POINTER(ctypes.c_float))(ctypes.byref(value))
        return float(value.value)
    finally:
        for one in (meter, device, maker):
            if one:
                system.method(one, 2)()
        ole.CoUninitialize()


class Loud:
    def __init__(self, level=None):
        self.level = level or peak
        self.heard = -1e9

    def tick(self, now):
        try:
            if self.level() > HEARD:
                self.heard = now
        except Exception:               # динамиков нет: значит, и ставить на паузу нечего
            journal.note()

    def playing(self, now):
        return now - self.heard < RECENT
