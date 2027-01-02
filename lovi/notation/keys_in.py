"""MIDI-клавиатура (Windows — winmm, Mac — CoreMIDI): нажатая клавиша → сигнал. На других системах молчит."""
import sys

from PySide6.QtCore import QObject, Signal


def events(data):
    """Байты MIDI → [(клавиша, сила 0…1)]; сила 0 — клавишу отпустили. Всё прочее пропускаем."""
    found, at = [], 0
    while at < len(data):
        status = data[at]
        kind = status & 0xF0
        if status < 0x80:
            at += 1
            continue
        size = 1 if status >= 0xF0 else 2 if kind in (0xC0, 0xD0) else 3
        if kind in (0x80, 0x90) and at + 2 < len(data):
            found.append((data[at + 1] & 0x7F, (data[at + 2] & 0x7F) / 127 if kind == 0x90 else 0.0))
        at += size
    return found


def packets(read, start, round_up):
    """Пройти список пакетов CoreMIDI (упакован по 4 байта) и отдать байты каждого. read(адрес, сколько) → bytes."""
    count = int.from_bytes(read(start, 4), "little")
    at = start + 4
    for _ in range(min(count, 512)):
        length = int.from_bytes(read(at + 8, 2), "little")
        yield read(at + 10, length)
        at += 10 + length
        if round_up:                                    # на Apple Silicon следующий пакет начинается с кратного четырём
            at = (at + 3) & ~3


class KeysIn(QObject):
    pressed = Signal(int, float)
    released = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.handle = self.name = None
        self.proc = None

    def open(self):
        """Имя подключённой клавиатуры или None. Можно звать повторно: вдруг её только что воткнули."""
        if sys.platform == "darwin" and not self.handle:
            return self.open_mac()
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

    def open_mac(self):
        import ctypes
        import platform
        try:
            midi = ctypes.CDLL("/System/Library/Frameworks/CoreMIDI.framework/CoreMIDI")
            core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            ref, number = ctypes.c_void_p, ctypes.c_uint32
            text = core.CFStringCreateWithCString
            text.restype, text.argtypes = ref, [ref, ctypes.c_char_p, number]
            midi.MIDIGetNumberOfSources.restype = ctypes.c_ulong
            midi.MIDIGetSource.restype, midi.MIDIGetSource.argtypes = number, [ctypes.c_ulong]
            count = midi.MIDIGetNumberOfSources()
            if not count:
                return None
            round_up = platform.machine() == "arm64"
            kind = ctypes.CFUNCTYPE(None, ref, ref, ref)

            def heard(listing, _, __):
                for data in packets(ctypes.string_at, listing, round_up):
                    for key, force in events(data):
                        self.pressed.emit(key, force) if force else self.released.emit(key)
            self.proc = kind(heard)                          # держим ссылку: иначе колбэк соберёт мусорщик
            midi.MIDIClientCreate.argtypes = [ref, ref, ref, ctypes.POINTER(number)]
            midi.MIDIInputPortCreate.argtypes = [number, ref, kind, ref, ctypes.POINTER(number)]
            midi.MIDIPortConnectSource.argtypes = [number, number, ref]
            client, port = number(), number()
            if midi.MIDIClientCreate(text(None, b"LOVI", 0x08000100), None, None, ctypes.byref(client)):
                return None
            if midi.MIDIInputPortCreate(client, text(None, b"LOVI in", 0x08000100), self.proc, None, ctypes.byref(port)):
                return None
            for index in range(count):
                midi.MIDIPortConnectSource(port, midi.MIDIGetSource(index), None)
            name = ref()
            midi.MIDIObjectGetStringProperty.argtypes = [number, ref, ctypes.POINTER(ref)]
            label = ref.in_dll(midi, "kMIDIPropertyDisplayName")
            buffer = ctypes.create_string_buffer(256)
            core.CFStringGetCString.argtypes = [ref, ctypes.c_char_p, ctypes.c_long, number]
            if not midi.MIDIObjectGetStringProperty(midi.MIDIGetSource(0), label, ctypes.byref(name)) \
                    and core.CFStringGetCString(name, buffer, 256, 0x08000100):
                self.name = buffer.value.decode("utf-8", "replace")
            else:
                self.name = "MIDI-клавиатура"
            self.handle, self.midi, self.client = True, midi, client
        except (OSError, AttributeError, ValueError):
            return None
        return self.name

    def close(self):
        if self.handle and sys.platform == "darwin":
            self.midi.MIDIClientDispose(self.client)
            self.handle = None
        if self.handle:
            self.winmm.midiInStop(self.handle)
            self.winmm.midiInReset(self.handle)
            self.winmm.midiInClose(self.handle)
            self.handle = None
