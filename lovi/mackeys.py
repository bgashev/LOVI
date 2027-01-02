"""Mac: клавиатура, мышь и раскладки напрямую через систему, без сторонних библиотек.

Перехват (CGEventTap) вешаем на главный цикл: его обработчики идут в главном потоке, а раскладки (TIS) macOS разрешает
спрашивать только оттуда — из другого потока программа с окнами просто падает. Кому раскладка нужна из своего потока,
тот идёт через on_main. Нужен один доступ: «Универсальный доступ».

keyboard и mouse повторяют ту часть pynput, которой пользуется LOVI."""
import ctypes
import sys
import threading

from PySide6.QtCore import QCoreApplication, QObject, QThread, Signal

MARK = 0x4C4F5649       # метка наших собственных нажатий: себя не слушаем
USER_DATA, KEYCODE, WHEEL = 42, 9, 11
KEY_DOWN, KEY_UP, FLAGS, SCROLL = 10, 11, 12, 22
CLICKS = {1: ("left", True), 2: ("left", False), 3: ("right", True), 4: ("right", False), 25: ("middle", True), 26: ("middle", False)}
OFF = (0xFFFFFFFE, 0xFFFFFFFF)                 # система выключила перехват: опоздали с ответом или так решил человек
SHIFT, CAPS, CONTROL, OPTION, COMMAND = 0x20000, 0x10000, 0x40000, 0x80000, 0x100000
SIDES = {56: 0x02, 60: 0x04, 59: 0x01, 62: 0x2000, 58: 0x20, 61: 0x40, 55: 0x08, 54: 0x10}   # свой бит у каждой стороны
# номера клавиш Mac → номера Windows: сторож раскладки один на обе системы. Печатные клавиши — 0x1000 + номер Mac
VK = {49: 0x20, 36: 0x0D, 76: 0x0D, 48: 0x09, 51: 0x08, 53: 0x1B, 56: 0xA0, 60: 0xA1, 57: 0x14, 59: 0xA2, 62: 0xA3,
      58: 0xA4, 61: 0xA5, 55: 0x5B, 54: 0x5C, 123: 0x25, 124: 0x27, 125: 0x28, 126: 0x26, 115: 0x24, 119: 0x23, 116: 0x21,
      121: 0x22, 117: 0x2E}
MASKS = {0x10: SHIFT, 0x11: CONTROL, 0x12: OPTION, 0x5B: COMMAND}


def vk_of(code):
    return VK.get(code, 0x1000 + code)


def code_of(vk):
    if vk >= 0x1000:
        return vk - 0x1000
    plain = {0x10: 56, 0x11: 59, 0x12: 58}
    return plain.get(vk, next((code for code, one in VK.items() if one == vk), None))


_libs = {}


def lib(name):
    if name not in _libs:
        _libs[name] = ctypes.CDLL(f"/System/Library/Frameworks/{name}.framework/{name}")
    return _libs[name]


def sig(library, name, result, *args):
    function = getattr(lib(library), name)
    function.restype, function.argtypes = result, list(args)
    return function


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


REF = ctypes.c_void_p
TAP = ctypes.CFUNCTYPE(REF, REF, ctypes.c_uint32, REF, REF)


# --- главный поток ------------------------------------------------------------------
class _Main(QObject):
    go = Signal(object)

    def __init__(self):
        super().__init__()
        self.go.connect(lambda job: job())


_main = None


def ready():
    """Позвать из главного потока, пока другие потоки ещё не просят его ни о чём."""
    global _main
    app = QCoreApplication.instance()
    if _main is None and app is not None:
        _main = _Main()
        _main.moveToThread(app.thread())


def on_main(work, fallback=None):
    """Сделать в главном потоке и дождаться ответа."""
    ready()
    app = QCoreApplication.instance()
    if app is None or QThread.currentThread() is app.thread():
        return work()
    done, out = threading.Event(), [fallback]

    def job():
        try:
            out[0] = work()
        finally:
            done.set()
    _main.go.emit(job)
    done.wait(.5)
    return out[0]


def trusted():
    try:
        return bool(sig("ApplicationServices", "AXIsProcessTrusted", ctypes.c_bool)())
    except (OSError, AttributeError):
        return False


# --- перехват -----------------------------------------------------------------------
class Tap:
    """Один перехват. heard(вид, событие) получает чужие нажатия; True — событие дальше не пускать."""

    def __init__(self, kinds, heard):
        self.kinds, self.heard = kinds, heard
        self.port = self.source = self.callback = None

    def start(self):
        if sys.platform != "darwin" or not trusted():      # без доступа перехват не создаётся
            return False
        try:
            create = sig("CoreGraphics", "CGEventTapCreate", REF, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                         ctypes.c_uint64, TAP, REF)
            self.callback = TAP(self.event)
            mask = 0
            for kind in self.kinds:
                mask |= 1 << kind
            self.port = create(1, 0, 0, mask, self.callback, None)          # сеанс, в начало очереди, можно не пускать дальше
            if not self.port:
                return False
            make = sig("CoreFoundation", "CFMachPortCreateRunLoopSource", REF, REF, REF, ctypes.c_long)
            self.source = make(None, self.port, 0)
            loop = sig("CoreFoundation", "CFRunLoopGetMain", REF)()
            mode = REF.in_dll(lib("CoreFoundation"), "kCFRunLoopCommonModes")
            sig("CoreFoundation", "CFRunLoopAddSource", None, REF, REF, REF)(loop, self.source, mode)
            self.enable(True)
            sig("CoreFoundation", "CFRunLoopWakeUp", None, REF)(loop)
            return True
        except (OSError, AttributeError, ValueError):
            return False

    def enable(self, on):
        sig("CoreGraphics", "CGEventTapEnable", None, REF, ctypes.c_bool)(self.port, on)

    def event(self, _proxy, kind, event, _info):
        try:
            if kind in OFF:
                if trusted():                   # доступ отняли — не включаем: иначе клавиатура встанет
                    self.enable(True)
                else:
                    self.stop()
                return event
            field = sig("CoreGraphics", "CGEventGetIntegerValueField", ctypes.c_int64, REF, ctypes.c_uint32)
            if field(event, USER_DATA) != MARK and self.heard(kind, event):
                return None
        except Exception:                       # наша ошибка не должна стоить человеку нажатия
            pass
        return event

    def stop(self):
        if not self.port:
            return
        try:
            self.enable(False)
            sig("CoreFoundation", "CFMachPortInvalidate", None, REF)(self.port)        # вместе с источником в цикле
            release = sig("CoreFoundation", "CFRelease", None, REF)
            release(self.source)
            release(self.port)
        except (OSError, AttributeError):
            pass
        self.port = self.source = None


def code(event):
    return int(sig("CoreGraphics", "CGEventGetIntegerValueField", ctypes.c_int64, REF, ctypes.c_uint32)(event, KEYCODE))


def flags(event):
    return int(sig("CoreGraphics", "CGEventGetFlags", ctypes.c_uint64, REF)(event))


def pressed(number, bits):
    """Событие модификатора: нажали его (True) или отпустили."""
    return bool(bits & SIDES.get(number, 0))


# --- та часть pynput, что нужна LOVI --------------------------------------------------
class Key:
    def __init__(self, name, vk):
        self.name, self.vk = name, vk

    def __repr__(self):
        return f"Key.{self.name}"


for _name, _vk in (("ctrl", 59), ("ctrl_r", 62), ("alt", 58), ("alt_r", 61), ("shift", 56), ("shift_r", 60), ("cmd", 55), ("cmd_r", 54),
                   ("caps_lock", 57), ("enter", 36), ("tab", 48), ("esc", 53), ("space", 49), ("backspace", 51), ("delete", 117),
                   ("home", 115), ("end", 119), ("page_up", 116), ("page_down", 121), ("left", 123), ("right", 124), ("down", 125), ("up", 126),
                   *zip((f"f{n}" for n in range(1, 21)),
                        (122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90))):
    setattr(Key, _name, Key(_name, _vk))
Key.ctrl_l, Key.alt_l, Key.shift_l, Key.cmd_l, Key.alt_gr = Key.ctrl, Key.alt, Key.shift, Key.cmd, Key.alt_r
SPECIAL = {one.vk: one for one in vars(Key).values() if isinstance(one, Key)}


class KeyCode:
    def __init__(self, vk, char):
        self.vk, self.char = vk, char


def typed(event):
    """Какой знак даёт это нажатие в нынешней раскладке."""
    read = sig("CoreGraphics", "CGEventKeyboardGetUnicodeString", None, REF, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
               ctypes.POINTER(ctypes.c_uint16))
    size, out = ctypes.c_ulong(0), (ctypes.c_uint16 * 8)()
    read(event, 8, ctypes.byref(size), out)
    return bytes(out)[:size.value * 2].decode("utf-16-le", "ignore") or None


class _Listener:
    kinds = ()

    def __init__(self):
        self.daemon = True
        self.tap = Tap(self.kinds, self.heard)

    def start(self):
        on_main(self.tap.start)

    def stop(self):
        on_main(self.tap.stop)


class _Keys(_Listener):
    kinds = (KEY_DOWN, KEY_UP, FLAGS)

    def __init__(self, on_press=None, on_release=None):
        super().__init__()
        self.on_press, self.on_release = on_press, on_release

    def heard(self, kind, event):
        number = code(event)
        key = SPECIAL.get(number) or KeyCode(number, typed(event))
        if kind == FLAGS and number == 57:                  # Caps Lock приходит одним событием
            calls = (self.on_press, self.on_release)
        elif kind == FLAGS:
            calls = (self.on_press if pressed(number, flags(event)) else self.on_release,)
        else:
            calls = (self.on_press if kind == KEY_DOWN else self.on_release,)
        for call in calls:
            if call:
                call(key)
        return False


class Button:
    def __init__(self, name):
        self.name = name


Button.left, Button.right, Button.middle = Button("left"), Button("right"), Button("middle")


class _Mouse(_Listener):
    kinds = (*CLICKS, SCROLL)

    def __init__(self, on_click=None, on_scroll=None):
        super().__init__()
        self.on_click, self.on_scroll = on_click, on_scroll

    def heard(self, kind, event):
        where = sig("CoreGraphics", "CGEventGetLocation", Point, REF)(event)
        if kind == SCROLL:
            turned = sig("CoreGraphics", "CGEventGetIntegerValueField", ctypes.c_int64, REF, ctypes.c_uint32)(event, WHEEL)
            if self.on_scroll:
                self.on_scroll(where.x, where.y, 0, turned)
        elif self.on_click:
            name, down = CLICKS[kind]
            self.on_click(where.x, where.y, getattr(Button, name), down)
        return False


class keyboard:
    Key, KeyCode, Listener = Key, KeyCode, _Keys


class mouse:
    Button, Listener = Button, _Mouse


# --- программы впереди ---------------------------------------------------------------
def _send(target, selector, result=REF, *args):
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.sel_registerName.restype, objc.sel_registerName.argtypes = REF, [ctypes.c_char_p]
    send = ctypes.CFUNCTYPE(result, REF, REF, *[kind for kind, _ in args])(("objc_msgSend", objc))
    return send(target, objc.sel_registerName(selector.encode()), *[value for _, value in args])


def _class(name):
    lib("AppKit")
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_getClass.restype, objc.objc_getClass.argtypes = REF, [ctypes.c_char_p]
    return objc.objc_getClass(name.encode())


def _pooled(work, fallback):
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_autoreleasePoolPush.restype = REF
    objc.objc_autoreleasePoolPop.argtypes = [REF]
    pool = objc.objc_autoreleasePoolPush()
    try:
        return work()
    except (OSError, AttributeError, ValueError):
        return fallback
    finally:
        objc.objc_autoreleasePoolPop(pool)


def _string(value):
    return (_send(value, "UTF8String", ctypes.c_char_p) or b"").decode("utf-8", "ignore") if value else ""


def front_pid():
    def work():
        app = _send(_send(_class("NSWorkspace"), "sharedWorkspace"), "frontmostApplication")
        return int(_send(app, "processIdentifier", ctypes.c_int32)) if app else 0
    return _pooled(work, 0)


def app_of(pid):
    """(имя программы строчными, её идентификатор)."""
    def work():
        app = _send(_class("NSRunningApplication"), "runningApplicationWithProcessIdentifier:", REF, (ctypes.c_int32, pid))
        if not app:
            return "", ""
        return _string(_send(app, "localizedName")).lower(), _string(_send(app, "bundleIdentifier")).lower()
    return _pooled(work, ("", ""))


def secure_input():
    """Система сама закрыла ввод: курсор в поле пароля."""
    try:
        return bool(sig("Carbon", "IsSecureEventInputEnabled", ctypes.c_bool)())
    except (OSError, AttributeError):
        return True


# --- раскладки и клавиатура для сторожа ------------------------------------------------
def _text(ref):
    out = ctypes.create_string_buffer(64)
    ok = sig("CoreFoundation", "CFStringGetCString", ctypes.c_bool, REF, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32)(ref, out, 64, 0x08000100)
    return out.value.decode("utf-8", "ignore") if ok else ""


def _property(source, name):
    key = REF.in_dll(lib("Carbon"), name)
    return sig("Carbon", "TISGetInputSourceProperty", REF, REF, REF)(source, key)


def _language(source):
    found = _property(source, "kTISPropertyInputSourceLanguages")
    if not found or not sig("CoreFoundation", "CFArrayGetCount", ctypes.c_long, REF)(found):
        return ""
    return _text(sig("CoreFoundation", "CFArrayGetValueAtIndex", REF, REF, ctypes.c_long)(found, 0))[:2]


class Board:
    """Та же клавиатура, что guard.Board на Windows, только для Mac. Номера клавиш наружу — как в Windows."""
    LANGS = ("ru", "en", "kk")

    def __init__(self):
        self.kept = {}          # раскладки, которые уже видели: ссылку держим, чтобы не пропала
        self.hands = None
        ready()

    # --- клавиши ---
    def _flags(self):
        return int(sig("CoreGraphics", "CGEventSourceFlagsState", ctypes.c_uint64, ctypes.c_int32)(1))

    def down(self, vk):
        return bool(self._flags() & MASKS.get(vk, 0))

    def held(self):
        bits = self._flags()
        return bool(bits & SHIFT), bool(bits & CAPS)

    def front(self):
        return front_pid()

    def program(self, window):
        return app_of(window)[0]

    def bundle(self, window):
        return app_of(window)[1]

    def playing(self):
        return False

    def _inject(self):
        if self.hands is None:
            from .touchpad import inject
            self.hands = inject.system()
        return self.hands

    def _press(self, number, bits=0):
        hands = self._inject()
        for down in (True, False):
            event = hands.cg.CGEventCreateKeyboardEvent(None, number, down)
            hands.cg.CGEventSetFlags(event, bits)          # зажатый человеком Option стёр бы целое слово
            hands._post(event)

    def tap(self, vk, with_=()):
        number = code_of(vk)
        if number is None:
            return
        bits = 0
        for one in with_:
            bits |= MASKS.get(one, 0)
        self._press(number, bits)

    def erase(self, count):
        for _ in range(count):
            self._press(51)

    def put(self, words):
        self._inject().text(words)

    # --- раскладки: только главный поток ---
    def _sources(self):
        """[(язык, ссылка)] включённых раскладок."""
        listing = sig("Carbon", "TISCreateInputSourceList", REF, REF, ctypes.c_bool)(None, False)
        if not listing:
            return []
        count = sig("CoreFoundation", "CFArrayGetCount", ctypes.c_long, REF)(listing)
        at = sig("CoreFoundation", "CFArrayGetValueAtIndex", REF, REF, ctypes.c_long)
        keep = sig("CoreFoundation", "CFRetain", REF, REF)
        out = []
        for index in range(count):
            source = at(listing, index)
            if not _property(source, "kTISPropertyUnicodeKeyLayoutData"):      # эмодзи, палитры и прочее не раскладки
                continue
            name = _text(_property(source, "kTISPropertyInputSourceID"))
            if name not in self.kept:
                self.kept[name] = keep(source)
            out.append((_language(self.kept[name]), self.kept[name]))
        sig("CoreFoundation", "CFRelease", None, REF)(listing)
        return out

    def of(self, lang):
        return on_main(lambda: next((ref for tongue, ref in self._sources() if tongue == lang), None))

    def current(self):
        def work():
            source = sig("Carbon", "TISCopyCurrentKeyboardLayoutInputSource", REF)()
            if not source:
                return ""
            lang = _language(source)
            sig("CoreFoundation", "CFRelease", None, REF)(source)
            return lang if lang in self.LANGS else ""
        return on_main(work, "")

    def switch(self, lang):
        found = self.of(lang)
        if found:
            on_main(lambda: sig("Carbon", "TISSelectInputSource", ctypes.c_int32, REF)(found))

    def sign(self, vk, scan, shift, caps, layout=None):
        """Какой знак даёт клавиша. None — клавиша не печатает."""
        def work():
            source = layout or sig("Carbon", "TISCopyCurrentKeyboardLayoutInputSource", REF)()
            try:
                data = _property(source, "kTISPropertyUnicodeKeyLayoutData") if source else None
                if not data:
                    return None
                table = sig("CoreFoundation", "CFDataGetBytePtr", REF, REF)(data)
                kind = sig("Carbon", "LMGetKbdType", ctypes.c_uint8)()
                dead, size, out = ctypes.c_uint32(0), ctypes.c_ulong(0), (ctypes.c_uint16 * 4)()
                translate = sig("Carbon", "UCKeyTranslate", ctypes.c_int32, REF, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32,
                                ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_ulong,
                                ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_uint16))
                failed = translate(table, scan, 0, (2 if shift else 0) | (4 if caps else 0), kind, 1, ctypes.byref(dead), 4,
                                   ctypes.byref(size), out)
                made = "" if failed else bytes(out)[:size.value * 2].decode("utf-16-le", "ignore")
                return made[:1] if made[:1].isprintable() and made else None
            finally:
                if source and not layout:
                    sig("CoreFoundation", "CFRelease", None, REF)(source)
        return on_main(work)
