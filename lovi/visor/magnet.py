"""Магнит: курсор слегка тянется к кнопке, когда рука у неё притормаживает. Только Windows:
кнопку называет UI Automation, та же служба, которой пользуются экранные дикторы.

pull() считает тягу (проверяется без Windows), Magnet в своём потоке спрашивает, что под курсором."""
import ctypes
import math
import sys
import threading
import time

AVAILABLE = sys.platform == "win32"
REACH = 20              # за сколько точек до кнопки она начинает тянуть
MOST = 18               # сильнее этого курсор не уводим
INSET = 12              # на столько точек заводим внутрь кнопки, дальше человек ведёт сам
LEAVE = 30              # уходит от кнопки быстрее этого (точек в секунду): не держим
SLOW, FAST = 260, 750   # медленнее SLOW тянет в полную силу, быстрее FAST не мешает вовсе
# виды элементов, по которым щёлкают: кнопка, флажок, список, ссылка, пункты, вкладка, дерево
CLICKABLE = {50000, 50002, 50003, 50005, 50007, 50011, 50013, 50019, 50024, 50029, 50031}
SMALL = {50006, 50020}  # значок и подпись внутри кнопки: берём, только если они маленькие
AROUND = ((0, 0), (15, 0), (-15, 0), (0, 12), (0, -12))


def fits(kind, rect):
    """Похоже ли на кнопку: вид подходящий и размер не во весь экран."""
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    if width < 8 or height < 8:
        return False
    if kind in CLICKABLE:
        return width <= 420 and height <= 120
    return kind in SMALL and width <= 180 and height <= 44


def apart(x, y, rect):
    left, top, right, bottom = rect
    return math.hypot(max(left - x, 0, x - right), max(top - y, 0, y - bottom))


def pull(x, y, rect, speed, way=(0.0, 0.0)):
    """Куда и насколько сдвинуть курсор из точки (x, y): чуть внутрь кнопки, но не дальше MOST.
    way — куда курсор движется. Уже на кнопке или уходит от неё: не трогаем, иначе он «липнет»."""
    if rect is None or speed >= FAST:
        return 0.0, 0.0
    far = apart(x, y, rect)
    if far > REACH or not far:
        return 0.0, 0.0
    left, top, right, bottom = rect
    inner_x, inner_y = min(INSET, (right - left) * .3), min(INSET, (bottom - top) * .3)
    dx = min(max(x, left + inner_x), right - inner_x) - x
    dy = min(max(y, top + inner_y), bottom - inner_y) - y
    length = math.hypot(dx, dy)
    if way[0] * dx + way[1] * dy < -LEAVE * length:
        return 0.0, 0.0
    if length > MOST:
        dx, dy = dx * MOST / length, dy * MOST / length
    share = (1 - .5 * far / REACH) * min(max((FAST - speed) / (FAST - SLOW), 0.0), 1.0)
    return dx * share, dy * share


class Automation:
    """Тонкая обёртка над UI Automation без сторонних библиотек."""

    def __init__(self):
        from ..hotkey import system
        self.system = system
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, 0)
        self.ole, self.maker = ole, ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1,
                                ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")),
                                ctypes.byref(self.maker)):
            raise OSError("UI Automation недоступна")

    def under(self, x, y):
        """(вид, (left, top, right, bottom)) элемента в точке экрана или None."""
        from ctypes import wintypes
        method, void = self.system.method, ctypes.c_void_p
        thing = void()
        if method(self.maker, 7, wintypes.POINT, ctypes.POINTER(void))(wintypes.POINT(int(x), int(y)),
                                                                     ctypes.byref(thing)) or not thing:
            return None
        try:
            kind, box = ctypes.c_int(), wintypes.RECT()
            if method(thing, 21, ctypes.POINTER(ctypes.c_int))(ctypes.byref(kind)):
                return None
            if method(thing, 43, ctypes.POINTER(wintypes.RECT))(ctypes.byref(box)):
                return None
            return kind.value, (box.left, box.top, box.right, box.bottom)
        finally:
            method(thing, 2)()

    def close(self):
        if self.maker:
            self.system.method(self.maker, 2)()
            self.maker = None
        self.ole.CoUninitialize()


def nearest(look, x, y):
    """Кнопка под курсором или рядом с ним. look(x, y) — как Automation.under."""
    best = None
    for dx, dy in AROUND:
        found = look(x + dx, y + dy)
        if found is None or not fits(*found):
            continue
        rect = found[1]
        if not dx and not dy:
            return rect
        if best is None or apart(x, y, rect) < apart(x, y, best):
            best = rect
    return best


class Magnet(threading.Thread):
    """where() — где курсор, wanted() — нужен ли магнит сейчас. rect — кнопка рядом или None."""

    def __init__(self, where, wanted):
        super().__init__(daemon=True, name="visor-magnet")
        self.where, self.wanted = where, wanted
        self.rect = None
        self.over = threading.Event()

    def run(self):
        try:
            automation = Automation()
        except OSError:
            return
        last, asked = None, 0.0
        try:
            while not self.over.wait(.05):
                if not self.wanted():
                    self.rect, last = None, None
                    continue
                x, y = self.where()
                now = time.monotonic()
                if last and abs(x - last[0]) + abs(y - last[1]) < 4 and now - asked < .5:
                    continue
                last, asked = (x, y), now
                try:
                    self.rect = nearest(automation.under, x, y)
                except (OSError, ValueError):      # окно закрылось прямо под курсором
                    self.rect = None
        finally:
            automation.close()

    def stop(self):
        self.over.set()
        if self.is_alive():
            self.join(1.0)
