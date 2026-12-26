"""Руки Clicker: мышь ставится в точку, клавиши и текст идут туда же, куда печатает человек."""
import ctypes
import math
import sys
import time

from ..touchpad import inject

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
CORNER = 3           # точек до угла экрана: мышь туда случайно не заезжает


class Hands:
    def __init__(self):
        self.own = inject.system()
        self.spot = (400.0, 300.0)       # где мышь, если системы нет (проверки)
        self.last, self.quiet = None, 0.0      # quiet: до этого времени Esc наш собственный

    def allowed(self):
        return self.own.allowed()

    def ask(self):
        return self.own.ask()

    # --- мышь ---
    def where(self):
        if WINDOWS:
            from ctypes import wintypes
            point = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            return float(point.x), float(point.y)
        if MAC:
            point = self.own._where()
            return point.x, point.y
        return self.spot

    def put(self, x, y):
        if WINDOWS:
            ctypes.windll.user32.SetCursorPos(int(round(x)), int(round(y)))
        elif MAC:
            held = "left" in self.own.held
            self.own._mouse(6 if held else 5, 0, self.own._clamp(x, y))
        else:
            self.spot = (x, y)
            self.own.done.append(("at", round(x), round(y)))
        self.last = (x, y)

    def go(self, x, y, seconds=.14, stop=lambda: False):
        """Доехать, а не прыгнуть: кнопки с подсветкой успевают понять, что мышь над ними."""
        a, b = self.where()
        steps = max(1, min(24, int(math.hypot(x - a, y - b) / 24)))
        for n in range(1, steps + 1):
            if stop():
                return
            k = n / steps
            k = k * k * (3 - 2 * k)
            self.put(a + (x - a) * k, b + (y - b) * k)
            if steps > 1:
                time.sleep(seconds / steps)

    def click(self, x, y, button="left", count=1, stop=lambda: False):
        self.go(x, y, stop=stop)
        if stop():
            return
        time.sleep(.03)
        for n in range(1, count + 1):
            self.own._button(button, True, n)
            time.sleep(.03)
            self.own._button(button, False, n)
            time.sleep(.05)

    def drag(self, x, y, to_x, to_y, stop=lambda: False):
        self.go(x, y, stop=stop)
        if stop():
            return
        self.own.button("left", True)
        try:
            time.sleep(.09)
            self.go(to_x, to_y, .45, stop)
            time.sleep(.09)
        finally:
            self.own.button("left", False)       # что бы ни случилось, кнопка не останется зажатой

    def wheel(self, lines):
        for _ in range(abs(int(lines))):
            self.own._scroll(0, (120 if WINDOWS else 40) * (1 if lines > 0 else -1))
            time.sleep(.03)

    # --- клавиатура ---
    def text(self, value, stop=lambda: False):
        for line in value.splitlines(keepends=True) or [value]:
            for a in range(0, len(line), 24):
                if stop():
                    return
                self.own.text(line[a:a + 24])
                time.sleep(.02)

    def keys(self, combo):
        if "esc" in combo.lower():
            self.quiet = time.monotonic() + .4
        if WINDOWS or MAC:
            from ..hotkey import system
            return system.press(combo)
        self.own.done.append(("combo", combo))

    # --- «хватит» ---
    def halted(self):
        """Человек нажал Esc или рывком увёл мышь в угол."""
        mine = time.monotonic() < self.quiet
        if WINDOWS and not mine and ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            return "Esc"
        if MAC and not mine:
            state = self.own.cg.CGEventSourceKeyState
            state.restype, state.argtypes = ctypes.c_bool, [ctypes.c_int32, ctypes.c_uint16]
            if state(0, 53):
                return "Esc"
        x, y = self.where()
        if self.last and math.hypot(x - self.last[0], y - self.last[1]) < 2:
            return ""                            # мышь там, куда её поставили мы сами
        for a, b, c, d in screens():
            if (abs(x - a) <= CORNER or abs(x - c + 1) <= CORNER) and (abs(y - b) <= CORNER or abs(y - d + 1) <= CORNER):
                return "угол"
        return ""


def screens():
    """Границы мониторов в координатах мыши: [(слева, сверху, справа, снизу)]"""
    if WINDOWS:
        from ctypes import wintypes
        out = []
        kind = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.RECT), ctypes.c_void_p)

        def one(_m, _d, rect, _p):
            r = rect.contents
            out.append((r.left, r.top, r.right, r.bottom))
            return 1
        ctypes.windll.user32.EnumDisplayMonitors(None, None, kind(one), 0)
        return out
    from PySide6.QtGui import QGuiApplication
    return [(g.x(), g.y(), g.x() + g.width(), g.y() + g.height()) for g in (s.geometry() for s in QGuiApplication.screens())]
