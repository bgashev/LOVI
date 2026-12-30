"""Мышь и клавиатура системы для Visor: поставить курсор, нажать, прокрутить и заметить,
что человек взялся за настоящую мышь или клавиши."""
import ctypes
import time

from ..touchpad import inject

# кнопки мыши (1–6), служебные коды и «кнопки» геймпада (0xC3–0xDA: их шлёт и дрожащий стик) не клавиши
WIN_KEYS = tuple(code for code in range(0x08, 0xFF) if code not in (0x0A, 0x0B, 0x0F) and not 0xC3 <= code <= 0xDA)
STUCK = 8.0      # клавиша, «нажатая» дольше, залипла в системе (так бывает после Win+L): не считаем
ESC_WIN, ESC_MAC = 0x1B, 53


class Base:
    """Общее для систем: где курсор, куда его поставить, что нажать."""

    def __init__(self, hands):
        self.hands = hands            # touchpad.inject: кнопки и колесо
        self.since = {}               # {код клавиши: с какого мига нажата}

    def where(self):
        raise NotImplementedError

    def screen(self):
        """(x, y, ширина, высота) всего рабочего стола."""
        raise NotImplementedError

    def _to(self, x, y):
        raise NotImplementedError

    def to(self, x, y):
        self._to(x, y)

    def keys(self):
        """Коды клавиш, которые система сейчас считает нажатыми."""
        return ()

    def typing(self):
        now = time.monotonic()
        self.since = {code: self.since.get(code, now) for code in self.keys()}
        return any(now - since < STUCK for since in self.since.values())

    def idle(self):
        """Сколько секунд не трогали мышь и клавиши; None, если система не говорит."""
        return None

    def escape(self):
        return False

    def do(self, action):
        kind = action[0]
        if kind == "to":
            self.to(action[1], action[2])
        elif kind in ("down", "up"):
            self.hands.button(action[1], kind == "down")
        elif kind == "click":
            self.hands.click(action[1])
        elif kind == "scroll":
            self.hands.scroll(action[1], action[2])
        elif kind == "zoom":
            for _ in range(min(abs(action[1]), 4)):
                self.hands.action("zoom_in" if action[1] > 0 else "zoom_out")
        elif kind == "key":
            self.hands.key(action[1])
        elif kind == "action":
            self.hands.action(action[1])
        elif kind == "media":
            self.hands.media(action[1])

    def release(self):
        self.hands.release()

    def allowed(self):
        return self.hands.allowed()

    def ask(self):
        return self.hands.ask()


class Windows(Base):
    def __init__(self):
        super().__init__(inject.Windows())
        from ctypes import wintypes
        self.user, self.Point = self.hands.user, wintypes.POINT

    def where(self):
        point = self.Point()
        self.user.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def screen(self):
        m = self.user.GetSystemMetrics
        return m(76), m(77), max(m(78), 1), max(m(79), 1)

    def _to(self, x, y):
        left, top, width, height = self.screen()
        nx = int(((x - left) * 65536 + 32768) // width)
        ny = int(((y - top) * 65536 + 32768) // height)
        self.hands._mouse(0x0001 | 0x8000 | 0x4000, nx, ny)     # MOVE | ABSOLUTE | VIRTUALDESK

    def idle(self):
        class Last(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("when", ctypes.c_uint)]
        last = Last(ctypes.sizeof(Last), 0)
        if not self.user.GetLastInputInfo(ctypes.byref(last)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - last.when) & 0xFFFFFFFF) / 1000

    def keys(self):
        return [code for code in WIN_KEYS if code != ESC_WIN and self.user.GetAsyncKeyState(code) & 0x8000]

    def escape(self):
        return bool(self.user.GetAsyncKeyState(ESC_WIN) & 0x8000)


class Mac(Base):
    def __init__(self):
        super().__init__(inject.Mac())
        self.hands.cg.CGEventSourceKeyState.restype = ctypes.c_bool
        self.hands.cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]

    def where(self):
        point = self.hands._where()
        return round(point.x), round(point.y)

    def screen(self):
        cg = self.hands.cg
        ids, count = (ctypes.c_uint32 * 8)(), ctypes.c_uint32()
        cg.CGGetActiveDisplayList(8, ids, ctypes.byref(count))
        rects = [cg.CGDisplayBounds(ids[i]) for i in range(count.value)]
        if not rects:
            return 0, 0, 1440, 900
        left, top = min(r.x for r in rects), min(r.y for r in rects)
        return (left, top, max(r.x + r.w for r in rects) - left, max(r.y + r.h for r in rects) - top)

    def _to(self, x, y):
        held = self.hands.held
        kind, button = (6, 0) if "left" in held else (7, 1) if "right" in held else (5, 0)
        self.hands._mouse(kind, button, self.hands._clamp(x, y))

    def idle(self):
        since = self.hands.cg.CGEventSourceSecondsSinceLastEventType
        since.restype, since.argtypes = ctypes.c_double, [ctypes.c_int32, ctypes.c_uint32]
        return float(since(1, 0xFFFFFFFF))

    def keys(self):
        down = self.hands.cg.CGEventSourceKeyState
        return [code for code in range(0, 127) if code != ESC_MAC and down(1, code)]

    def escape(self):
        return bool(self.hands.cg.CGEventSourceKeyState(1, ESC_MAC))


class Record(Base):
    """Для проверок: ничего не нажимает, только помнит."""

    def __init__(self, screen=(0, 0, 1920, 1080)):
        super().__init__(inject.Record())
        self.area, self.at = screen, [screen[2] // 2, screen[3] // 2]

    def where(self):
        return tuple(self.at)

    def screen(self):
        return self.area

    def _to(self, x, y):
        self.at = [round(x), round(y)]
        self.hands.done.append(("to", self.at[0], self.at[1]))


def system():
    if inject.WINDOWS:
        return Windows()
    if inject.MAC:
        return Mac()
    return Record()
