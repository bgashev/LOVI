"""Горячая клавиша на всю систему: нажатие и отпускание (Windows — ctypes, Mac — pynput)."""
import ctypes
import sys
import threading

from PySide6.QtCore import QObject, Qt, Signal

WINDOWS = sys.platform == "win32"
# ключ: (название, нужные модификаторы, главная клавиша). Правый Ctrl работает сам по себе.
COMBOS = {"ctrl_space": ("Ctrl + Пробел", (0x11,), 0x20),
          "ctrl_alt_space": ("Ctrl + Alt + Пробел", (0x11, 0x12), 0x20),
          "f9": ("F9", (), 0x78),
          "right_ctrl": ("Правый Ctrl", (), 0xA3)}
MODIFIER_KEYS = (0xA3, 0xA2, 0xA0, 0xA1, 0xA4, 0xA5)
# отпускание любого из них прерывает «держу сочетание»: Ctrl, Alt, Shift, Win (левые и правые)
RELEASING = (0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)
REHOOK_MS = 4000

# Своё сочетание хранится как «custom:ctrl+alt:T»: модификаторы и одна клавиша
# (буква, цифра, F1–F24, пробел). Так его пишут и «Диктовка везде», и «Текст на экране».
if sys.platform == "darwin":
    MODS = {"ctrl": ("Control", 0x11), "alt": ("Option", 0x12), "shift": ("Shift", 0x10), "win": ("Command", 0x5B)}
else:
    MODS = {"ctrl": ("Ctrl", 0x11), "alt": ("Alt", 0x12), "shift": ("Shift", 0x10), "win": ("Win", 0x5B)}
MAC_KEYS = dict(zip("ASDFHGZXCVBQWERYT123465", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17,
                                                  18, 19, 20, 21, 22, 23)))
MAC_KEYS.update({"9": 25, "7": 26, "8": 28, "0": 29, "O": 31, "U": 32, "I": 34, "P": 35, "L": 37,
                 "J": 38, "K": 40, "N": 45, "M": 46})


def custom(combo):
    """«custom:ctrl+alt:T» → (подпись, модификаторы, клавиша) для Windows; None — не сочетание."""
    if not isinstance(combo, str) or not combo.startswith("custom:"):
        return None
    try:
        _, mods, key = combo.split(":", 2)
    except ValueError:
        return None
    mods = [m for m in mods.split("+") if m]
    if any(m not in MODS for m in mods):
        return None
    if len(key) == 1 and (key.isdigit() or "A" <= key <= "Z"):
        main = ord(key)
    elif key == "SPACE":
        main = 0x20
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        main = 0x6F + int(key[1:])
    else:
        return None
    if not mods and not key.startswith("F"):   # одна буква без Ctrl/Alt мешала бы печатать
        return None
    words = [MODS[m][0] for m in mods] + ["Пробел" if key == "SPACE" else key]
    return " + ".join(words), tuple(MODS[m][1] for m in mods), main


def entry(combo, table=COMBOS):
    return table.get(combo) or custom(combo)


def label(combo, table=COMBOS):
    """Подпись сочетания для экрана; неизвестное — как «Ctrl + Пробел» по умолчанию."""
    found = entry(combo, table)
    return found[0] if found else next(iter(table.values()))[0]


def from_qt(key, modifiers, mac=False):
    """Нажатие в окне записи → «custom:…» или None, если такую клавишу не берём."""
    names = []
    control, meta = (Qt.MetaModifier, Qt.ControlModifier) if mac else (Qt.ControlModifier, Qt.MetaModifier)
    for flag, name in ((control, "ctrl"), (Qt.AltModifier, "alt"), (Qt.ShiftModifier, "shift"),
                       (meta, "win")):
        if modifiers & flag:
            names.append(name)
    if Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        token = chr(key)
    elif key == Qt.Key_Space:
        token = "SPACE"
    elif Qt.Key_F1 <= key <= Qt.Key_F24:
        token = f"F{key - Qt.Key_F1 + 1}"
    else:
        return None
    combo = f"custom:{'+'.join(names)}:{token}"
    return combo if custom(combo) else None


def trusted():
    """Mac: есть ли у программы «Универсальный доступ». Спрашиваем систему каждый раз заново."""
    if sys.platform != "darwin":
        return True
    try:
        lib = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        lib.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(lib.AXIsProcessTrusted())
    except (OSError, AttributeError):
        return True


class Hotkey(QObject):
    pressed = Signal()
    released = Signal()
    table = COMBOS      # «Текст с экрана» слушает свои сочетания

    def __init__(self, parent=None):
        super().__init__(parent)
        self.combo, self.thread, self.thread_id = "ctrl_space", None, 0
        self.working, self.held = False, False
        self.missing = False   # на Mac не установлен pynput: клавиши не слышим вовсе
        self.up = threading.Event()
        self.listener = None

    def choose(self, combo):
        base = type(self).table
        found = custom(combo)
        if found:
            self.table = {**base, combo: found}   # сначала таблица, потом ключ: перехват читает их на лету
            self.combo = combo
        elif combo in base:
            self.table = base
            self.combo = combo

    def modifiers_up(self):
        """Отпущены ли Ctrl, Alt, Shift и Win: печатать при зажатых нельзя, будут сочетания клавиш."""
        if not WINDOWS:
            return True
        user = ctypes.windll.user32
        # Shift и Win тоже: в своём сочетании они могут быть, а с ними буквы станут командами
        return not any(user.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C))

    # --- Windows ------------------------------------------------------------------------
    def start(self):
        if self.thread or self.listener:
            return self.working
        if WINDOWS:
            self.up.clear()
            self.thread = threading.Thread(target=self.hook, daemon=True)
            self.thread.start()
            self.up.wait(2)
        else:
            self.pynput()
        return self.working

    def hook(self):
        from ctypes import wintypes
        user, kernel = ctypes.windll.user32, ctypes.windll.kernel32

        class Info(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM,
                                       wintypes.LPARAM)
        user.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM,
                                        wintypes.LPARAM]
        user.CallNextHookEx.restype = ctypes.c_ssize_t
        user.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, ctypes.c_void_p, wintypes.DWORD]
        user.SetWindowsHookExW.restype = ctypes.c_void_p
        self.thread_id = kernel.GetCurrentThreadId()

        def down(vk):
            if vk == 0x5B:   # Win: левая или правая
                return bool(user.GetAsyncKeyState(0x5B) & 0x8000 or user.GetAsyncKeyState(0x5C) & 0x8000)
            return bool(user.GetAsyncKeyState(vk) & 0x8000)

        def proc(code, w, l):
            if code >= 0:
                info = ctypes.cast(l, ctypes.POINTER(Info)).contents
                found = self.table.get(self.combo)
                if found and not info.flags & 0x10:  # свои же нажатия при печати не трогаем
                    _, mods, main = found
                    pressing = w in (0x100, 0x104)
                    if info.vk == main:
                        swallow = main not in MODIFIER_KEYS
                        if pressing:
                            if not self.held and all(down(m) for m in mods):
                                self.held = True
                                self.pressed.emit()
                                return 1 if swallow else user.CallNextHookEx(None, code, w, l)
                            if self.held and swallow:
                                return 1  # повтор зажатой клавиши
                        elif self.held:
                            self.held = False
                            self.released.emit()
                            return 1 if swallow else user.CallNextHookEx(None, code, w, l)
                    elif self.held and not pressing and mods and info.vk in RELEASING:
                        self.held = False  # отпустили Ctrl раньше пробела
                        self.released.emit()
            return user.CallNextHookEx(None, code, w, l)

        self.callback = proc_type(proc)
        handle = user.SetWindowsHookExW(13, self.callback, None, 0)
        self.working = bool(handle)
        self.up.set()
        user.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
        timer = user.SetTimer(None, 0, REHOOK_MS, None)
        message = wintypes.MSG()
        while self.working and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            # Windows молча снимает перехват, если программа раз не успела ответить (подвисание,
            # тяжёлая анимация). Поэтому ставим его заново каждые несколько секунд.
            if message.message == 0x0113 and not self.held:
                fresh = user.SetWindowsHookExW(13, self.callback, None, 0)
                if fresh:
                    if handle:
                        user.UnhookWindowsHookEx(handle)
                    handle = fresh
        user.KillTimer(None, timer)
        if handle:
            user.UnhookWindowsHookEx(handle)

    # --- Mac ----------------------------------------------------------------------------
    def pynput(self):
        try:
            from pynput import keyboard
        except ImportError:
            self.working, self.missing = False, True
            return
        sets = {"ctrl": {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r},
                "alt": {keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r,
                        getattr(keyboard.Key, "alt_gr", keyboard.Key.alt)},
                "shift": {keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r},
                "win": {keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r}}
        fixed = {"ctrl_space": (["ctrl"], "SPACE"), "f9": ([], "F9"),
                 "ctrl_alt_space": (["ctrl", "alt"], "SPACE"), "right_ctrl": ([], "RCTRL")}
        state = set()

        def wanted():
            """Сочетание читаем при каждом нажатии: его можно сменить, не перезапуская слушатель."""
            if self.combo in fixed:
                return fixed[self.combo]
            _, mods, token = self.combo.split(":", 2)
            return [m for m in mods.split("+") if m], token

        def matches(key, token):
            if token == "SPACE":
                return key == keyboard.Key.space
            if token == "RCTRL":
                return key == keyboard.Key.ctrl_r
            if token.startswith("F") and token[1:].isdigit():
                return key == getattr(keyboard.Key, token.lower(), None)
            return getattr(key, "vk", None) == MAC_KEYS.get(token)   # буква по месту, не по раскладке

        def press(key):
            state.add(key)
            need, token = wanted()
            if matches(key, token) and not self.held and all(state & sets[m] for m in need):
                self.held = True
                self.pressed.emit()

        def release(key):
            state.discard(key)
            if self.held and matches(key, wanted()[1]):
                self.held = False
                self.released.emit()

        self.listener = keyboard.Listener(on_press=press, on_release=release)
        self.listener.daemon = True
        self.listener.start()
        # без «Универсального доступа» слушатель запускается, но клавиш не слышит
        self.working = trusted()

    def stop(self):
        self.working = False
        if self.thread and self.thread_id and WINDOWS:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread.join(1)
        if self.listener:
            self.listener.stop()
        self.thread = self.listener = None
        self.thread_id, self.held = 0, False
