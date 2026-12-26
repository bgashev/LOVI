"""MIDI-клавиатура (Windows, winmm): нажатая клавиша → сигнал. На других системах молчит."""
import sys

from PySide6.QtCore import QObject, Signal


class KeysIn(QObject):
    pressed = Signal(int, float)
    released = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.handle = self.name = None
        self.proc = None

    def open(self):
        """Имя подключённой клавиатуры или None. Можно звать повторно: вдруг её только что воткнули."""
        if self.handle or sys.platform != "win32":
            return self.name
        import ctypes
        from ctypes import wintypes
        try:
            winmm = ctypes.WinDLL("winmm")
            if not winmm.midiInGetNumDevs():
                return None

            class Caps(ctypes.Structure):
                _fields_ = [("mid", wintypes.WORD), ("pid", wintypes.WORD), ("ver", wintypes.UINT),
                            ("name", wintypes.WCHAR * 32), ("support", wintypes.DWORD)]
            caps = Caps()
            winmm.midiInGetDevCapsW(ctypes.c_size_t(0), ctypes.byref(caps), ctypes.sizeof(caps))
            kind = ctypes.WINFUNCTYPE(None, ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t)

            def heard(_, message, __, data, ___):
                if message != 0x3C3:                     # MIM_DATA
                    return
                status, key, force = data & 0xF0, data >> 8 & 0x7F, data >> 16 & 0x7F
                if status == 0x90 and force:
                    self.pressed.emit(key, force / 127)
                elif status == 0x80 or status == 0x90:
                    self.released.emit(key)
            self.proc = kind(heard)                      # держим ссылку: иначе колбэк соберёт мусорщик
            handle = ctypes.c_void_p()
            if winmm.midiInOpen(ctypes.byref(handle), 0, self.proc, ctypes.c_size_t(0), 0x30000):
                return None
            winmm.midiInStart(handle)
            self.handle, self.name, self.winmm = handle, caps.name, winmm
        except (OSError, AttributeError):
            return None
        return self.name

    def close(self):
        if self.handle:
            self.winmm.midiInStop(self.handle)
            self.winmm.midiInReset(self.handle)
            self.winmm.midiInClose(self.handle)
            self.handle = None
