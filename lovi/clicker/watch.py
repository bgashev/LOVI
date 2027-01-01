"""«Записать»: человек показывает, Clicker запоминает. У каждого нажатия своя картинка места."""
import ctypes
import queue
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import eye, steps as made
from .. import journal

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
TWICE = .42             # с: два нажатия рядом быстрее этого — двойной клик
PULL = 14               # точек: дальше — это уже перетаскивание
LULL = 2.0              # с тишины перед клавишами запоминаем как «Подождать»
SIZES = ((132, 44), (190, 64), (280, 96), (420, 150))     # какой кусок вокруг нажатия берём


def cut(image, x, y, size):
    w, h = min(size[0], image.width), min(size[1], image.height)
    left = max(0, min(image.width - w, round(x - w / 2)))
    top = max(0, min(image.height - h, round(y - h / 2)))
    return image.crop((left, top, left + w, top + h)), (left, top)


def frame_for(image, x, y):
    """Самый маленький кусок вокруг точки, который ни с чем на экране не спутать: (картинка, угол)."""
    import numpy as np
    from PIL import ImageDraw
    for size in SIZES:
        part, corner = cut(image, x, y, size)
        if float(eye.grey(part).std()) < 7:
            continue                                  # пусто: ухватиться не за что
        rest = image.copy()
        ImageDraw.Draw(rest).rectangle((corner[0], corner[1], corner[0] + part.width, corner[1] + part.height),
                                       fill=tuple(int(v) for v in np.asarray(part).reshape(-1, 3).mean(axis=0)))
        if eye.look(rest, part)[2] < .88:
            return part, corner
    return part, corner


def whole_words(part):
    """Кусок без обрезанных краем слов: недочитанное слово даёт в названии абракадабру. None — целых слов нет."""
    import numpy as np
    a = eye.grey(part)
    ink = np.abs(a - np.median(a)) > 34
    rows = np.flatnonzero(ink[:, 2:-2].any(axis=1))
    if not len(rows):
        return None
    room, columns = max(5, round((rows[-1] - rows[0]) * .3)), ink.any(axis=0)
    left, right = 0, len(columns)
    if columns[:3].any():                              # слово касается левого края: отступаем до первого широкого просвета
        left = next((n for n in range(len(columns) - room) if not columns[n:n + room].any()), None)
    if columns[-3:].any():
        right = next((n for n in range(len(columns), room, -1) if not columns[n - room:n].any()), None)
    if left is None or right is None or right - left < 14 or not columns[left:right].any():
        return None
    return part.crop((left, 0, right, part.height))


def words_on(part):
    """Что написано на кнопке: для названия шага. Не прочиталось — пустая строка."""
    try:
        from ..screentext import engine
        langs = ["rus", "eng"]
        if engine.missing(langs):
            return ""
        part = whole_words(part)
        if part is None:
            return ""
        line = " ".join(engine.read(part, langs).split()).strip(" -–—_|.,:;")
        return line if 2 <= len(line) <= 26 and made.sound(line) else ""
    except Exception:
        return ""


class Builder:
    """События мыши и клавиш → шаги. Здесь нет системы, поэтому всё можно проверить."""

    def __init__(self, name=words_on):
        self.steps, self.name = [], name
        self.held, self.last, self.busy = None, None, 0.0      # нажатая кнопка; прошлое нажатие; время прошлого события

    def lull(self, now):
        gap, self.busy = now - self.busy if self.busy else 0.0, now
        return gap

    def down(self, button, x, y, now, image, corner=(0, 0), k=1.0):
        self.lull(now)
        self.held = (button, x, y, now, image, corner, k)

    def up(self, button, x, y, now):
        if self.held is None or self.held[0] != button:
            return
        _, x0, y0, began, image, corner, k = self.held
        self.held = None
        self.lull(now)
        if max(abs(x - x0), abs(y - y0)) > PULL and button == "left":
            return self.place("drag", x0, y0, image, corner, k, to=[round(x), round(y)])
        if self.last and button == "left" and now - self.last[2] < TWICE and max(abs(x - self.last[0]), abs(y - self.last[1])) < 6 \
                and self.steps and self.steps[-1]["kind"] == "click":
            self.steps[-1]["kind"] = "double"
            self.last = None
            return
        self.place("click" if button == "left" else "right", x0, y0, image, corner, k)
        self.last = (x, y, now) if button == "left" else None

    def place(self, kind, x, y, image, corner, k, **more):
        px, py = (x - corner[0]) * k, (y - corner[1]) * k
        part, at = frame_for(image, px, py)
        self.steps.append(made.new(kind, pic=made.pack(part), spot=[round(px - at[0]), round(py - at[1])], at=[round(x), round(y)], name=self.name(part), **more))

    def wheel(self, lines, now, at=None):
        self.lull(now)
        last = self.steps[-1] if self.steps else None
        if last and last["kind"] == "wheel" and (last["lines"] > 0) == (lines > 0):
            last["lines"] += lines
        else:
            self.steps.append(made.new("wheel", lines=lines, at=at and [round(v) for v in at]))

    def char(self, letter, now):
        """Набранная буква: подряд идущие складываются в одно «Ввести текст»."""
        gap = self.lull(now)
        last = self.steps[-1] if self.steps else None
        if last and last["kind"] == "text":
            last["value"] += letter
            return
        self.wait(gap)
        self.steps.append(made.new("text", value=letter))

    def key(self, combo, now):
        gap = self.lull(now)
        last = self.steps[-1] if self.steps else None
        if combo == "backspace" and last and last["kind"] == "text" and last["value"]:
            last["value"] = last["value"][:-1]         # исправил опечатку: в шаге останется уже верное
            if not last["value"]:
                self.steps.pop()
            return
        if combo == "enter" and last and last["kind"] == "text" and gap < LULL:
            last["value"] += "\n"
            return
        self.wait(gap)
        if last and last["kind"] == "keys" and gap < LULL:
            last["value"] += "\n" + combo
        else:
            self.steps.append(made.new("keys", value=combo))

    def wait(self, gap):
        if gap >= LULL and self.steps:
            self.steps.append(made.new("wait", seconds=float(min(10, round(gap)))))


class Watcher(QObject):
    """Слушает мышь и клавиши системы. Работа с картинками идёт в своём потоке, мышь не тормозит."""
    counted = Signal(int, str)          # сколько шагов и последний
    ended = Signal(object)              # готовые шаги

    def __init__(self, parent=None, mine=lambda x, y: False):
        super().__init__(parent)
        self.mine = mine                # нажатие по нашей же плашке не записываем
        self.line, self.on, self.paused = queue.Queue(), False, False
        self.shots, self.lock = [], threading.Lock()
        self.thread_id, self.listeners, self.skip = 0, [], set()

    def start(self):
        self.on, self.paused, self.build = True, False, Builder()
        self.up = threading.Event()
        self.working = True
        threading.Thread(target=self.film, daemon=True).start()
        threading.Thread(target=self.work, daemon=True).start()
        if WINDOWS:
            threading.Thread(target=self.windows, daemon=True).start()
            self.up.wait(2)
        elif MAC:
            self.mac()
        return self.working

    def stop(self):
        if not self.on:
            return
        self.on = False
        if self.thread_id:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread_id = 0
        for one in self.listeners:
            one.stop()
        self.listeners = []
        self.line.put(None)

    # --- снимки ---
    def film(self):
        """Держим последние кадры: место нужно таким, каким оно было до того, как на него навели мышь."""
        while self.on:
            began = time.monotonic()
            try:
                self.shoot()
            except Exception:
                journal.note()
            time.sleep(max(.25, min(1.2, (time.monotonic() - began) * 5)))     # не больше пятой части одного ядра

    def shoot(self, where=None):
        image, corner = eye.screen()
        if where is None:
            where = self.cursor()
        with self.lock:
            self.shots = [*self.shots[-3:], (time.monotonic(), image, corner, where)]

    def cursor(self):
        from .hands import Hands
        self.hand = getattr(self, "hand", None) or Hands()
        return self.hand.where()

    def clean(self, x, y):
        """Последний кадр, где мышь ещё не стояла на этом месте, если с тех пор оно не поменялось."""
        with self.lock:
            shots = list(self.shots)
        if not shots:
            image, corner = eye.screen()
            return image, corner
        k = eye.density()
        _, now, corner, _ = shots[-1]
        seen = eye.grey(cut(now, (x - corner[0]) * k, (y - corner[1]) * k, SIZES[1])[0])
        for _, image, side, (mx, my) in reversed(shots):
            if max(abs(mx - x) / 2, abs(my - y)) < 60:
                continue
            old = eye.grey(cut(image, (x - side[0]) * k, (y - side[1]) * k, SIZES[1])[0])
            if old.shape == seen.shape and float(abs(old - seen).mean()) < 24:
                return image, side
        return now, corner

    # --- события ---
    def put(self, *event):
        if self.on and not self.paused:
            self.line.put(event)

    def pressed(self, button, down, x, y):
        now = time.monotonic()
        if down and self.mine(x, y):
            self.skip.add(button)
            return
        if not down and button in self.skip:
            self.skip.discard(button)
            return
        if down:
            self.put("down", button, x, y, now, *self.clean(x, y), eye.density())
        else:
            self.put("up", button, x, y, now)

    def work(self):
        while True:
            event = self.line.get()
            if event is None:
                break
            try:
                getattr(self.build, event[0])(*event[1:])
            except Exception:
                continue
            if self.build.steps and event[0] != "down":
                self.counted.emit(len(self.build.steps), made.title(self.build.steps[-1]))
        self.shots = []
        self.ended.emit(self.build.steps)

    def windows(self):
        from ctypes import wintypes
        from ..hotkey.system import KEYS
        user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self.thread_id = kernel.GetCurrentThreadId()
        names = {code: name for name, code in KEYS.items() if name not in ("ctrl", "alt", "shift", "win")}
        names.update({0x6F + n: f"f{n}" for n in range(1, 25)})
        kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user.CallNextHookEx.argtypes, user.CallNextHookEx.restype = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t
        user.SetWindowsHookExW.argtypes, user.SetWindowsHookExW.restype = [ctypes.c_int, kind, ctypes.c_void_p, wintypes.DWORD], ctypes.c_void_p
        user.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user.GetKeyboardLayout.restype, user.GetKeyboardLayout.argtypes = ctypes.c_void_p, [wintypes.DWORD]
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_char_p, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, ctypes.c_void_p]

        class Mouse(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class Key(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        buttons = {0x201: ("left", True), 0x202: ("left", False), 0x204: ("right", True), 0x205: ("right", False)}
        held = lambda vk: bool(user.GetAsyncKeyState(vk) & 0x8000)

        def mouse(code, w, l):
            if code >= 0 and not self.paused:
                info = ctypes.cast(l, ctypes.POINTER(Mouse)).contents
                if not info.flags & 1:
                    if w in buttons:
                        self.pressed(*buttons[w], info.pt.x, info.pt.y)
                    elif w == 0x20A:
                        turned = ctypes.c_short(info.data >> 16).value
                        self.put("wheel", max(1, abs(turned) // 120) * (1 if turned > 0 else -1), time.monotonic(), (info.pt.x, info.pt.y))
            return user.CallNextHookEx(None, code, w, l)

        def letter(vk, scan):
            state = ctypes.create_string_buffer(256)
            if held(0x10):
                state[0x10] = 0x80
            if user.GetKeyState(0x14) & 1:
                state[0x14] = 1
            if held(0xA5):                       # правый Alt — это AltGr: им набирают знаки
                state[0x11] = state[0x12] = 0x80
            out = ctypes.create_unicode_buffer(8)
            layout = user.GetKeyboardLayout(user.GetWindowThreadProcessId(user.GetForegroundWindow(), None))
            got = user.ToUnicodeEx(vk, scan, state, out, 8, 4, layout)     # 4: не трогать состояние клавиатуры
            return out.value[:got] if got > 0 else ""

        def keys(code, w, l):
            if code >= 0 and w in (0x100, 0x104) and not self.paused:
                info = ctypes.cast(l, ctypes.POINTER(Key)).contents
                if not info.flags & 0x10 and info.vk not in (0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, *range(0xA0, 0xA6)):
                    mods = [name for name, vks in (("ctrl", (0x11,)), ("alt", (0x12,)), ("win", (0x5B, 0x5C))) if any(held(v) for v in vks)]
                    made_ = "" if mods and not held(0xA5) else letter(info.vk, info.scan)
                    if made_ and made_.isprintable():
                        self.put("char", made_, time.monotonic())
                    else:
                        main = names.get(info.vk) or (chr(info.vk).lower() if 0x30 <= info.vk <= 0x5A else "")
                        if main:
                            self.put("key", "+".join([*mods, *(["shift"] if held(0x10) else []), main]), time.monotonic())
            return user.CallNextHookEx(None, code, w, l)
        first, second = kind(mouse), kind(keys)
        hooks = [user.SetWindowsHookExW(14, first, None, 0), user.SetWindowsHookExW(13, second, None, 0)]
        self.working = all(hooks)
        self.up.set()
        message = wintypes.MSG()
        while self.on and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            pass
        for one in hooks:
            if one:
                user.UnhookWindowsHookEx(one)

    def mac(self):
        try:
            from pynput import keyboard, mouse
        except ImportError:
            self.working = False
            return
        from ..dictate.keys import trusted
        K, down = keyboard.Key, set()
        mods = {K.cmd: "ctrl", K.cmd_l: "ctrl", K.cmd_r: "ctrl", K.ctrl: "win", K.ctrl_l: "win", K.ctrl_r: "win", K.alt: "alt", K.alt_l: "alt", K.alt_r: "alt",
                K.shift: "shift", K.shift_l: "shift", K.shift_r: "shift"}
        names = {K.enter: "enter", K.tab: "tab", K.esc: "esc", K.space: "space", K.backspace: "backspace", K.delete: "delete", K.home: "home", K.end: "end",
                 K.page_up: "pageup", K.page_down: "pagedown", K.left: "left", K.right: "right", K.up: "up", K.down: "down"}
        names.update({getattr(K, f"f{n}"): f"f{n}" for n in range(1, 13)})
        from ..dictate.keys import MAC_KEYS
        by_place = {number: letter.lower() for letter, number in MAC_KEYS.items()}

        def press(key):
            if key in mods:
                return down.add(mods[key])
            strong = down & {"ctrl", "win"}
            letter = getattr(key, "char", None)
            now = time.monotonic()
            if key is K.space and not strong:
                return self.put("char", " ", now)
            if letter and not strong and letter.isprintable():
                return self.put("char", letter, now)
            main = names.get(key) or by_place.get(getattr(key, "vk", None))
            if main:
                self.put("key", "+".join([*[m for m in ("ctrl", "alt", "win", "shift") if m in down], main]), now)

        def click(x, y, button, pressed):
            if button in (mouse.Button.left, mouse.Button.right):
                self.pressed(button.name, pressed, x, y)
        self.listeners = [keyboard.Listener(on_press=press, on_release=lambda key: down.discard(mods.get(key))),
                          mouse.Listener(on_click=click, on_scroll=lambda x, y, dx, dy: dy and self.put("wheel", 1 if dy > 0 else -1, time.monotonic(), (x, y)))]
        for one in self.listeners:
            one.daemon = True
            one.start()
        self.working = trusted()
