"""Mac: чужие окна, что под курсором и играет ли звук — для Visor и записи экрана. Всё через системные библиотеки.

Заголовок окна впереди и элемент под курсором даёт «Универсальный доступ»; список окон с их местом виден и без него."""
import ctypes
import os

from .mackeys import REF, Point, _class, _pooled, _send, _string, app_of, front_pid, lib, sig

UTF8 = 0x08000100


class Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]


def _release(ref):
    if ref:
        sig("CoreFoundation", "CFRelease", None, REF)(ref)


def _cf(value):
    return sig("CoreFoundation", "CFStringCreateWithCString", REF, REF, ctypes.c_char_p, ctypes.c_uint32)(None, value.encode(), UTF8)


def _words(ref):
    if not ref or sig("CoreFoundation", "CFGetTypeID", ctypes.c_ulong, REF)(ref) != sig("CoreFoundation", "CFStringGetTypeID", ctypes.c_ulong)():
        return ""
    out = ctypes.create_string_buffer(1200)
    got = sig("CoreFoundation", "CFStringGetCString", ctypes.c_bool, REF, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32)(ref, out, 1200, UTF8)
    return out.value.decode("utf-8", "ignore") if got else ""


def _number(ref):
    value = ctypes.c_int64()
    if ref:
        sig("CoreFoundation", "CFNumberGetValue", ctypes.c_bool, REF, ctypes.c_long, REF)(ref, 4, ctypes.byref(value))
    return value.value


# --- окна ---------------------------------------------------------------------------
def windows():
    """[(номер, заголовок, номер процесса, (x, y, ширина, высота) в точках)]: обычные окна на экране, от переднего."""
    try:
        listing = sig("CoreGraphics", "CGWindowListCopyWindowInfo", REF, ctypes.c_uint32, ctypes.c_uint32)(1 | 16, 0)
        if not listing:
            return []
        count = sig("CoreFoundation", "CFArrayGetCount", ctypes.c_long, REF)(listing)
        at = sig("CoreFoundation", "CFArrayGetValueAtIndex", REF, REF, ctypes.c_long)
        get = sig("CoreFoundation", "CFDictionaryGetValue", REF, REF, REF)
        keys = {name: REF.in_dll(lib("CoreGraphics"), name) for name in
                ("kCGWindowNumber", "kCGWindowName", "kCGWindowOwnerName", "kCGWindowOwnerPID", "kCGWindowLayer", "kCGWindowBounds")}
        bounds = sig("CoreGraphics", "CGRectMakeWithDictionaryRepresentation", ctypes.c_bool, REF, ctypes.POINTER(Rect))
        out = []
        for index in range(count):
            one = at(listing, index)
            pid = _number(get(one, keys["kCGWindowOwnerPID"]))
            box = Rect()
            if _number(get(one, keys["kCGWindowLayer"])) or pid == os.getpid() or not bounds(get(one, keys["kCGWindowBounds"]), ctypes.byref(box)):
                continue
            if box.w < 60 or box.h < 60:
                continue
            owner, name = _words(get(one, keys["kCGWindowOwnerName"])), _words(get(one, keys["kCGWindowName"]))
            title = f"{name} — {owner}" if name and owner and name != owner else name or owner
            out.append((int(_number(get(one, keys["kCGWindowNumber"]))), title, int(pid),
                        (round(box.x), round(box.y), round(box.w), round(box.h))))
        _release(listing)
        return out
    except (OSError, AttributeError, ValueError):
        return []


def find(number):
    return next((one for one in windows() if one[0] == number), None)


def activate(pid):
    def work():
        app = _send(_class("NSRunningApplication"), "runningApplicationWithProcessIdentifier:", REF, (ctypes.c_int32, pid))
        if app:
            _send(app, "activateWithOptions:", ctypes.c_bool, (ctypes.c_ulong, 2))
    _pooled(work, None)


def programs():
    """Имена программ с окнами и значком в Dock, строчными."""
    def work():
        running = _send(_send(_class("NSWorkspace"), "sharedWorkspace"), "runningApplications")
        out = []
        for index in range(_send(running, "count", ctypes.c_ulong)):
            app = _send(running, "objectAtIndex:", REF, (ctypes.c_ulong, index))
            if _send(app, "activationPolicy", ctypes.c_long) == 0 and _send(app, "processIdentifier", ctypes.c_int32) != os.getpid():
                out.append(_string(_send(app, "localizedName")).lower())
        return [name for name in out if name]
    return _pooled(work, [])


# --- «Универсальный доступ» ------------------------------------------------------------
def _attribute(element, name):
    """Значение свойства; вернувшееся нужно освободить."""
    key, out = _cf(name), REF()
    failed = sig("ApplicationServices", "AXUIElementCopyAttributeValue", ctypes.c_int32, REF, REF, ctypes.POINTER(REF))(element, key, ctypes.byref(out))
    _release(key)
    return None if failed else out.value


def front():
    """(заголовок окна впереди, имя программы строчными)."""
    try:
        pid = front_pid()
        if not pid:
            return "", ""
        app = sig("ApplicationServices", "AXUIElementCreateApplication", REF, ctypes.c_int32)(pid)
        window = _attribute(app, "AXFocusedWindow") if app else None
        named = _attribute(window, "AXTitle") if window else None
        title = _words(named)
        for one in (named, window, app):
            _release(one)
        return title, app_of(pid)[0]
    except (OSError, AttributeError, ValueError):
        return "", ""


def under(x, y):
    """(роль, (left, top, right, bottom)) элемента в точке экрана или None."""
    system = sig("ApplicationServices", "AXUIElementCreateSystemWide", REF)()
    element = REF()
    failed = sig("ApplicationServices", "AXUIElementCopyElementAtPosition", ctypes.c_int32, REF, ctypes.c_float, ctypes.c_float,
                 ctypes.POINTER(REF))(system, x, y, ctypes.byref(element))
    try:
        if failed or not element.value:
            return None
        role, place, size = (_attribute(element.value, name) for name in ("AXRole", "AXPosition", "AXSize"))
        value = sig("ApplicationServices", "AXValueGetValue", ctypes.c_bool, REF, ctypes.c_uint32, REF)
        spot, span = Point(), Point()
        got = bool(place and size and value(place, 1, ctypes.byref(spot)) and value(size, 2, ctypes.byref(span)))
        name = _words(role)
        for one in (role, place, size):
            _release(one)
        return (name, (spot.x, spot.y, spot.x + span.x, spot.y + span.y)) if got else None
    finally:
        _release(element.value)
        _release(system)


# --- звук ---------------------------------------------------------------------------
class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _read(thing, selector):
    address = _Address(int.from_bytes(selector, "big"), int.from_bytes(b"glob", "big"), 0)
    value, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
    failed = sig("CoreAudio", "AudioObjectGetPropertyData", ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(_Address), ctypes.c_uint32,
                 REF, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32))(thing, ctypes.byref(address), 0, None,
                                                                                       ctypes.byref(size), ctypes.byref(value))
    return 0 if failed else value.value


def sounding():
    """Играет ли что-то через выбранные динамики. Уровня macOS не даёт: только «устройство занято»."""
    device = _read(1, b"dOut")
    return bool(device) and bool(_read(device, b"gone"))
