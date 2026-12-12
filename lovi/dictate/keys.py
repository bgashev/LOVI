"""Горячая клавиша на всю систему: нажатие и отпускание (Windows — ctypes, Mac — pynput)."""
import ctypes
import sys
import threading

from PySide6.QtCore import QObject, Signal

WINDOWS = sys.platform == "win32"
# ключ: (название, нужные модификаторы, главная клавиша). Правый Ctrl работает сам по себе.
COMBOS = {"ctrl_space": ("Ctrl + Пробел", (0x11,), 0x20),
          "ctrl_alt_space": ("Ctrl + Alt + Пробел", (0x11, 0x12), 0x20),
          "f9": ("F9", (), 0x78),
          "right_ctrl": ("Правый Ctrl", (), 0xA3)}
MODIFIER_KEYS = (0xA3, 0xA2, 0xA0, 0xA1, 0xA4, 0xA5)
REHOOK_MS = 4000


class Hotkey(QObject):
    pressed = Signal()
    released = Signal()
    table = COMBOS      # «Текст с экрана» слушает свои сочетания

    def __init__(self, parent=None):
        super().__init__(parent)
        self.combo, self.thread, self.thread_id = "ctrl_space", None, 0
        self.working, self.held = False, False
        self.up = threading.Event()
        self.listener = None

    def choose(self, combo):
        if combo in self.table:
            self.combo = combo

    def modifiers_up(self):
        """Отпущены ли Ctrl и Alt: печатать при зажатом Ctrl нельзя, будут сочетания клавиш."""
        if not WINDOWS:
            return True
        user = ctypes.windll.user32
        return not any(user.GetAsyncKeyState(vk) & 0x8000 for vk in (0x11, 0x12))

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
            return bool(user.GetAsyncKeyState(vk) & 0x8000)

        def proc(code, w, l):
            if code >= 0:
                info = ctypes.cast(l, ctypes.POINTER(Info)).contents
                if not info.flags & 0x10:  # свои же нажатия при печати не трогаем
                    _, mods, main = self.table[self.combo]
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
                    elif self.held and not pressing and mods and info.vk in (
                            0x11, 0x12, 0xA2, 0xA3, 0xA4, 0xA5):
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
            self.working = False
            return
        names = {"ctrl_space": ({keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r},
                                keyboard.Key.space), "f9": (set(), keyboard.Key.f9),
                 "ctrl_alt_space": ({keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.alt,
                                     keyboard.Key.alt_l}, keyboard.Key.space),
                 "right_ctrl": (set(), keyboard.Key.ctrl_r)}
        state = set()

        def press(key):
            state.add(key)
            mods, main = names[self.combo]
            if key == main and not self.held and (not mods or state & mods):
                self.held = True
                self.pressed.emit()

        def release(key):
            state.discard(key)
            if self.held and key == names[self.combo][1]:
                self.held = False
                self.released.emit()

        self.listener = keyboard.Listener(on_press=press, on_release=release)
        self.listener.daemon = True
        self.listener.start()
        self.working = True

    def stop(self):
        self.working = False
        if self.thread and self.thread_id and WINDOWS:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread.join(1)
        if self.listener:
            self.listener.stop()
        self.thread = self.listener = None
        self.thread_id, self.held = 0, False
