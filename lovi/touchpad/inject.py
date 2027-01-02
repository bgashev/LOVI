"""Нажатия и движения мыши в самой системе: Windows (SendInput) и macOS (CoreGraphics)."""
import ctypes
import sys

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
# имя клавиши → (код Windows, код macOS)
KEYS = {"enter": (0x0D, 36), "back": (0x08, 51), "tab": (0x09, 48), "esc": (0x1B, 53),
        "space": (0x20, 49), "left": (0x25, 123), "up": (0x26, 126), "right": (0x27, 124),
        "down": (0x28, 125), "ctrl": (0x11, 59), "alt": (0x12, 58), "shift": (0x10, 56),
        "win": (0x5B, 55), "cmd": (0x11, 55), "d": (0x44, 2), "plus": (0xBB, 24),
        "minus": (0xBD, 27), "f11": (0x7A, 103), "pageup": (0x21, 116),
        "pagedown": (0x22, 121), "printscreen": (0x2C, 105), "s": (0x53, 1), "3": (0x33, 20),
        "4": (0x34, 21)}
MEDIA = {"play": (0xB3, 16), "next": (0xB0, 17), "prev": (0xB1, 18), "mute": (0xAD, 7),
         "quieter": (0xAE, 1), "louder": (0xAF, 0)}  # на macOS — коды NX
# жесты тремя и четырьмя пальцами → сочетание клавиш
ACTIONS = {
    "overview": (("win", "tab"), ("ctrl", "up")),
    "desktop": (("win", "d"), ("f11",)),
    "app_next": (("alt", "tab"), ("cmd", "tab")),
    "app_prev": (("alt", "shift", "tab"), ("cmd", "shift", "tab")),
    "space_next": (("ctrl", "win", "right"), ("ctrl", "right")),
    "space_prev": (("ctrl", "win", "left"), ("ctrl", "left")),
    "zoom_in": (("ctrl", "plus"), ("cmd", "plus")),
    "zoom_out": (("ctrl", "minus"), ("cmd", "minus")),
    "shot": (("win", "printscreen"), ("cmd", "shift", "3")),        # весь экран, файл и буфер обмена
    "snip": (("win", "shift", "s"), ("cmd", "shift", "4")),          # выделить область
}


class Base:
    """Общая часть: накопление дробных сдвигов и отпускание всего зажатого."""

    def __init__(self):
        self.rest = [0.0, 0.0]
        self.wheel = [0.0, 0.0]
        self.held = set()

    def allowed(self):
        return True

    def ask(self):
        """Попросить у системы нужное разрешение; True, если оно уже есть."""
        return self.allowed()

    def move(self, dx, dy):
        self.rest[0] += dx
        self.rest[1] += dy
        x, y = int(self.rest[0]), int(self.rest[1])
        if x or y:
            self.rest[0] -= x
            self.rest[1] -= y
            self._move(x, y)

    def scroll(self, dx, dy):
        """dy > 0 — содержимое едет вверх страницы (колесо от себя). Единицы — «пиксели»."""
        self.wheel[0] += dx
        self.wheel[1] += dy
        x, y = int(self.wheel[0]), int(self.wheel[1])
        if x or y:
            self.wheel[0] -= x
            self.wheel[1] -= y
            self._scroll(x, y)

    def button(self, name, down):
        if name not in ("left", "right", "middle"):
            return
        if down:
            self.held.add(name)
        elif name in self.held:
            self.held.discard(name)
        else:
            return
        self._button(name, down)

    def click(self, name, count=1):
        for number in range(1, max(1, min(int(count), 3)) + 1):
            self._button(name, True, number)
            self._button(name, False, number)

    def release(self):
        """Телефон пропал: ничего не должно остаться зажатым."""
        for name in list(self.held):
            self.button(name, False)

    def combo(self, names):
        codes = [KEYS[n] for n in names]
        for code in codes:
            self._key(code, True)
        for code in reversed(codes):
            self._key(code, False)

    def action(self, name):
        found = ACTIONS.get(name)
        if found:
            self.combo(found[1 if MAC else 0])

    def key(self, name):
        if name in KEYS:
            self.combo((name,))

    def media(self, name):
        if name in MEDIA:
            self._media(MEDIA[name])

    def text(self, value):
        raise NotImplementedError


class Windows(Base):
    def __init__(self):
        super().__init__()
        from ctypes import wintypes
        pointer = ctypes.POINTER(ctypes.c_ulong)

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", pointer)]

        class Keyboard(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", pointer)]

        class Union(ctypes.Union):
            _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]

        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", Union)]

        self.Mouse, self.Keyboard, self.Union, self.Input = Mouse, Keyboard, Union, Input
        self.user = ctypes.windll.user32

    def _send(self, item):
        self.user.SendInput(1, ctypes.byref(item), ctypes.sizeof(item))

    def _mouse(self, flags, dx=0, dy=0, data=0):
        self._send(self.Input(0, self.Union(mouse=self.Mouse(dx, dy, data & 0xFFFFFFFF, flags, 0,
                                                             None))))

    def _move(self, x, y):
        self._mouse(0x0001, x, y)

    def _scroll(self, x, y):
        if y:
            self._mouse(0x0800, data=y)
        if x:
            self._mouse(0x1000, data=x)

    def _button(self, name, down, number=1):
        self._mouse({"left": (0x0002, 0x0004), "right": (0x0008, 0x0010),
                     "middle": (0x0020, 0x0040)}[name][0 if down else 1])

    def _vk(self, vk, down):
        extended = 0x0001 if vk in (0x25, 0x26, 0x27, 0x28, 0x21, 0x22, 0x5B) or vk >= 0xAD \
            and vk <= 0xB3 else 0
        self._send(self.Input(1, self.Union(keyboard=self.Keyboard(
            vk, 0, extended | (0 if down else 0x0002), 0, None))))

    def _key(self, code, down):
        self._vk(code[0], down)

    def _media(self, code):
        self._vk(code[0], True)
        self._vk(code[0], False)

    def text(self, value):
        raw = value.encode("utf-16-le")
        for i in range(0, len(raw), 2):
            unit = int.from_bytes(raw[i:i + 2], "little")
            if unit == 10:
                self.key("enter")
                continue
            for flags in (0x0004, 0x0004 | 0x0002):
                self._send(self.Input(1, self.Union(keyboard=self.Keyboard(0, unit, flags, 0, None))))


class Mac(Base):
    FLAGS = {55: 1 << 20, 59: 1 << 18, 58: 1 << 19, 56: 1 << 17}

    def __init__(self):
        super().__init__()
        found = "/System/Library/Frameworks/"
        self.cg = ctypes.CDLL(found + "CoreGraphics.framework/CoreGraphics")
        self.cf = ctypes.CDLL(found + "CoreFoundation.framework/CoreFoundation")
        self.ax = ctypes.CDLL(found + "ApplicationServices.framework/ApplicationServices")

        class Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

        self.Point = Point
        cg, ref = self.cg, ctypes.c_void_p
        cg.CGEventCreate.restype = ref
        cg.CGEventCreate.argtypes = [ref]
        cg.CGEventGetLocation.restype = Point
        cg.CGEventGetLocation.argtypes = [ref]
        cg.CGEventCreateMouseEvent.restype = ref
        cg.CGEventCreateMouseEvent.argtypes = [ref, ctypes.c_uint32, Point, ctypes.c_uint32]
        cg.CGEventCreateKeyboardEvent.restype = ref
        cg.CGEventCreateKeyboardEvent.argtypes = [ref, ctypes.c_uint16, ctypes.c_bool]
        cg.CGEventCreateScrollWheelEvent.restype = ref
        cg.CGEventCreateScrollWheelEvent.argtypes = [ref, ctypes.c_uint32, ctypes.c_uint32,
                                                     ctypes.c_int32, ctypes.c_int32]
        cg.CGEventPost.argtypes = [ctypes.c_uint32, ref]
        cg.CGEventSetIntegerValueField.argtypes = [ref, ctypes.c_uint32, ctypes.c_int64]
        cg.CGEventSetFlags.argtypes = [ref, ctypes.c_uint64]
        cg.CGEventKeyboardSetUnicodeString.argtypes = [ref, ctypes.c_ulong,
                                                       ctypes.POINTER(ctypes.c_uint16)]
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        cg.CGGetActiveDisplayList.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                              ctypes.POINTER(ctypes.c_uint32)]

        class Rect(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double),
                        ("w", ctypes.c_double), ("h", ctypes.c_double)]

        cg.CGDisplayBounds.restype = Rect
        cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
        self.cf.CFRelease.argtypes = [ref]
        self.flags = 0

    def allowed(self):
        self.ax.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(self.ax.AXIsProcessTrusted())

    def ask(self):
        """Без этого вызова LOVI не появляется в списке «Универсальный доступ» и включить нечего:
        обычная проверка только читает состояние. Системное окно показывается один раз."""
        if self.allowed():
            return True
        try:
            ref, cf = ctypes.c_void_p, self.cf
            key = ref.in_dll(self.ax, "kAXTrustedCheckOptionPrompt")
            yes = ref.in_dll(cf, "kCFBooleanTrue")
            cf.CFDictionaryCreate.restype = ref
            cf.CFDictionaryCreate.argtypes = [ref, ctypes.POINTER(ref), ctypes.POINTER(ref),
                                              ctypes.c_long, ref, ref]
            options = cf.CFDictionaryCreate(
                None, (ref * 1)(key.value), (ref * 1)(yes.value), 1,
                ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
                ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")))
            self.ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
            self.ax.AXIsProcessTrustedWithOptions.argtypes = [ref]
            ok = bool(self.ax.AXIsProcessTrustedWithOptions(options))
            cf.CFRelease(options)
            return ok
        except (AttributeError, ValueError, OSError):
            self.open_settings()
            return False

    def open_settings(self):
        import subprocess
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security"
                          "?Privacy_Accessibility"])

    def _post(self, event):
        if event:
            self.cg.CGEventSetIntegerValueField(event, 42, 0x4C4F5649)     # метка «нажала LOVI» (mackeys.MARK)
            self.cg.CGEventPost(0, event)
            self.cf.CFRelease(event)

    def _where(self):
        event = self.cg.CGEventCreate(None)
        point = self.cg.CGEventGetLocation(event)
        self.cf.CFRelease(event)
        return point

    def _clamp(self, x, y):
        ids, count = (ctypes.c_uint32 * 8)(), ctypes.c_uint32()
        self.cg.CGGetActiveDisplayList(8, ids, ctypes.byref(count))
        best = None
        for number in range(count.value):
            r = self.cg.CGDisplayBounds(ids[number])
            cx = min(max(x, r.x), r.x + r.w - 1)
            cy = min(max(y, r.y), r.y + r.h - 1)
            far = (cx - x) ** 2 + (cy - y) ** 2
            if best is None or far < best[0]:
                best = (far, cx, cy)
        return self.Point(best[1], best[2]) if best else self.Point(x, y)

    def _mouse(self, kind, button=0, point=None, number=1):
        event = self.cg.CGEventCreateMouseEvent(None, kind, point or self._where(), button)
        self.cg.CGEventSetIntegerValueField(event, 1, number)
        self._post(event)

    def _move(self, x, y):
        here = self._where()
        point = self._clamp(here.x + x, here.y + y)
        kind, button = ((6, 0) if "left" in self.held else (7, 1) if "right" in self.held
                        else (5, 0))
        self._mouse(kind, button, point)

    def _scroll(self, x, y):
        self._post(self.cg.CGEventCreateScrollWheelEvent(None, 0, 2, y, -x))

    def _button(self, name, down, number=1):
        button, pair = {"left": (0, (1, 2)), "right": (1, (3, 4)), "middle": (2, (25, 26))}[name]
        self._mouse(pair[0 if down else 1], button, number=number)

    def _key(self, code, down):
        flag = self.FLAGS.get(code[1], 0)
        self.flags = self.flags | flag if down else self.flags & ~flag
        event = self.cg.CGEventCreateKeyboardEvent(None, code[1], down)
        self.cg.CGEventSetFlags(event, self.flags)
        self._post(event)

    def _media(self, code):
        import subprocess
        script = {16: 'tell application "System Events" to key code 100',
                  7: "set volume output muted not (output muted of (get volume settings))",
                  1: "set volume output volume ((output volume of (get volume settings)) - 6)",
                  0: "set volume output volume ((output volume of (get volume settings)) + 6)",
                  17: 'tell application "System Events" to key code 101',
                  18: 'tell application "System Events" to key code 98'}[code[1]]
        subprocess.Popen(["osascript", "-e", script])

    def text(self, value):
        for line_number, line in enumerate(value.split("\n")):
            if line_number:
                self.key("enter")
            for start in range(0, len(line), 16):
                raw = line[start:start + 16].encode("utf-16-le")
                units = (ctypes.c_uint16 * (len(raw) // 2)).from_buffer_copy(raw)
                for down in (True, False):
                    event = self.cg.CGEventCreateKeyboardEvent(None, 0, down)
                    self.cg.CGEventKeyboardSetUnicodeString(event, len(units), units)
                    self._post(event)


class Record(Base):
    """Ничего не нажимает, только запоминает: для проверок и прочих систем."""

    def __init__(self):
        super().__init__()
        self.done = []

    def _move(self, x, y):
        self.done.append(("move", x, y))

    def _scroll(self, x, y):
        self.done.append(("scroll", x, y))

    def _button(self, name, down, number=1):
        self.done.append(("button", name, down))

    def _key(self, code, down):
        self.done.append(("key", code[0], down))

    def _media(self, code):
        self.done.append(("media", code[0]))

    def text(self, value):
        self.done.append(("text", value))


def system():
    if WINDOWS:
        return Windows()
    if MAC:
        return Mac()
    return Record()
