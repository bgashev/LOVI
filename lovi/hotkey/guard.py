"""Сторож раскладки: «ghbdtn» само становится «привет». Включает его только человек.

Тем же слухом живут сокращения: «=адрес» разворачивается в полный адрес. В памяти живёт одно текущее слово, на диск и в сеть не уходит ничего. Поля паролей, терминалы, редакторы кода и игры
пропускаем. Backspace сразу после исправления возвращает как было, и это слово больше не трогаем."""
import ctypes
import json
import queue
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..dictate import typer
from . import system, textwork
from .short import match, typed

SKIP = ("windowsterminal", "cmd", "powershell", "pwsh", "conhost", "code", "pycharm", "idea", "devenv", "sublime_text", "putty", "mstsc", "keepass", "bitwarden", "1password", "notepad++")
VAULTS = ("keepass", "bitwarden", "1password", "lastpass")    # здесь молчат и сокращения
SURE = 3.2                  # на столько бит на тройку чужая раскладка должна быть правдоподобнее
RARE = 17.0                 # столько «стоит» тройка, которой в языке нет
_data = None


def data():
    global _data
    if _data is None:
        _data = json.loads(Path(__file__).with_name("letters.json").read_text(encoding="utf-8"))
        for key in ("ru_words", "en_words"):
            _data[key] = set(_data[key])
    return _data


def odd(word, lang):
    """Насколько слово чужое для языка: средняя «цена» тройки букв."""
    table, line = data()[lang], f"^{word}$"
    return sum(table.get(line[i:i + 3], RARE) for i in range(len(line) - 2)) / max(1, len(line) - 2)


def judge(word):
    """Исправленное слово или None. Знаки по краям остаются: «ghbdtn!» → «привет!»."""
    if len(word) < 2 or len(word) > 32 or re.search(r"\d|https?:|www|@|\\|_", word):
        return None
    latin, russian = bool(re.search("[a-zA-Z]", word)), bool(re.search("[а-яёА-ЯЁ]", word))
    if latin == russian or word.isupper() and len(word) < 6 or re.search(r"[a-zа-я][A-ZА-Я]", word):
        return None
    lang, other = ("en", "ru") if latin else ("ru", "en")
    tail = re.search(r"[!?…)\"]*$", word)[0]            # эти знаки в обеих раскладках человек видит сам
    body = word[:len(word) - len(tail)] if tail else word
    best = None
    for cut in (0, 1) if latin and body[-1:] in ",." else (0,):     # «ghbdtn,» — запятая или «б»
        part, end = (body[:-1], body[-1]) if cut else (body, "")
        made = textwork.swap_layout(part)
        clean = made.lower()
        if not re.fullmatch("[а-яё-]+" if other == "ru" else "[a-z'-]+", clean) or not clean:
            continue
        mine, theirs = odd(re.sub(r"[^a-zа-яё]", "", part.lower()) or "ъъъ", lang), odd(clean, other)
        if len(clean) <= 4:
            good = clean in data()[other + "_words"] and part.lower() not in data()[lang + "_words"] and mine - theirs > 1.5
        else:
            good = mine - theirs > SURE and theirs < 14.5
        if good and (best is None or theirs < best[0]):
            best = theirs, made + end
    return best[1] + tail if best else None


def secret():
    """Стоит ли курсор в поле пароля. Не удалось узнать — считаем, что да: лучше промолчать."""
    try:
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, 0)
        maker, thing = ctypes.c_void_p(), ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1,
                                ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")), ctypes.byref(maker)):
            return True
        try:
            if system.method(maker, 8, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(thing)) or not thing:
                return True
            answer = (ctypes.c_ubyte * 24)()                                # VARIANT
            if system.method(thing, 10, ctypes.c_int, ctypes.c_void_p)(30019, ctypes.byref(answer)):
                return True
            return bool(answer[8] or answer[9])
        finally:
            for one in (thing, maker):
                if one:
                    system.method(one, 2)()
    except (OSError, AttributeError):
        return True


class Guard(QObject):
    """Слушает слово, пока человек его печатает, и на пробеле решает, той ли раскладкой оно набрано."""
    fixed = Signal(str, str)            # было, стало
    grown = Signal(str)                 # развернули сокращение
    ENDS = {0x20: " ", 0x0D: "\n", 0x09: "\t"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread, self.thread_id, self.on = None, 0, False
        self.word, self.window, self.last = "", None, None      # last: (было, стало, чем кончилось, когда)
        self.leave = set()
        self.jobs = queue.Queue()
        self.layout, self.short, self.expand = True, [], None       # чинить ли раскладку; сокращения и кто их вставляет
        self.busy = False               # печатаем сами: себя не слушаем (Mac своих нажатий не помечает)
        self.ear = None

    def start(self):
        if self.on or not (system.WINDOWS or system.MAC):
            return self.on
        self.on = True
        self.jobs = queue.Queue()
        if system.MAC:
            return self.listen_mac()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        threading.Thread(target=self.fix, daemon=True).start()
        return True

    def stop(self):
        self.on, self.word, self.last = False, "", None
        self.jobs.put(None)
        if self.ear:
            self.ear.stop()
            self.rat.stop()
            self.ear = None
        if self.thread_id:
            system.user.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
        self.thread, self.thread_id = None, 0

    def listen_mac(self):
        """Mac: слушаем через pynput. Поля паролей macOS закрывает от слушателей сама."""
        try:
            from pynput import keyboard, mouse
        except ImportError:
            self.on = False
            return False
        down = set()
        rude = {k for k in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r, keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r)}

        def press(key):
            if self.busy:
                return
            if key in rude:
                down.add(key)
                self.word = ""
            elif key == keyboard.Key.space:
                self.end(" ", 0)
            elif key in (keyboard.Key.enter, keyboard.Key.tab):
                self.word = ""
            elif key == keyboard.Key.backspace:
                self.word = self.word[:-1]
            elif getattr(key, "char", None) and not down:
                self.letter(key.char)
            elif not hasattr(key, "char") and key not in (keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r, keyboard.Key.caps_lock):
                self.word = ""

        def click(*_):
            self.word = ""
        self.ear = keyboard.Listener(on_press=press, on_release=down.discard)
        self.rat = mouse.Listener(on_click=click)
        for one in (self.ear, self.rat):
            one.daemon = True
            one.start()
        threading.Thread(target=self.fix, daemon=True).start()
        from ..dictate import keys
        return keys.trusted()

    def letter(self, sign):
        """Ещё одна буква. Сокращение со знаком разворачивается сразу."""
        self.word = (self.word + sign)[-40:] if sign.isprintable() else ""
        if self.short and self.word:
            found = match(self.word, self.short)
            if found:
                word, self.word = self.word, ""
                self.jobs.put(("grow", found, word, "", self.window))

    def end(self, sign, window):
        """Слово кончилось."""
        word, self.word = self.word, ""
        if not word:
            return
        found = match(word, self.short, True) if self.short and sign == " " else None
        if found:
            self.jobs.put(("grow", found, word, sign, window))
        elif self.layout and system.WINDOWS and word.lower() not in self.leave:
            self.jobs.put(("fix", word, sign, window))

    def listen(self):
        from ctypes import wintypes
        user, kernel = system.user, system.kernel

        class Info(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]
        kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user.CallNextHookEx.argtypes, user.CallNextHookEx.restype = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t
        user.SetWindowsHookExW.argtypes, user.SetWindowsHookExW.restype = [ctypes.c_int, kind, ctypes.c_void_p, wintypes.DWORD], ctypes.c_void_p
        user.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user.GetKeyboardLayout.argtypes, user.GetKeyboardLayout.restype = [wintypes.DWORD], ctypes.c_void_p
        user.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_char_p, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, ctypes.c_void_p]
        self.thread_id = kernel.GetCurrentThreadId()

        def key(code, w, l):
            if code >= 0 and w in (0x100, 0x104):
                info = ctypes.cast(l, ctypes.POINTER(Info)).contents
                if not info.flags & 0x10:               # свои же нажатия не слушаем
                    self.heard(info.vk, info.scan)
            return user.CallNextHookEx(None, code, w, l)

        def mouse(code, w, l):
            if code >= 0 and w in (0x201, 0x204):       # щелчок: курсор уже в другом месте
                self.word, self.last = "", None
            return user.CallNextHookEx(None, code, w, l)
        self.kept = kind(key), kind(mouse)
        hooks = [user.SetWindowsHookExW(13, self.kept[0], None, 0), user.SetWindowsHookExW(14, self.kept[1], None, 0)]
        message = wintypes.MSG()
        while self.on and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            pass
        for hook in hooks:
            if hook:
                user.UnhookWindowsHookEx(hook)

    def heard(self, vk, scan):
        user = system.user
        down = lambda k: bool(user.GetAsyncKeyState(k) & 0x8000)
        if vk in (0x10, 0xA0, 0xA1, 0x14):              # Shift и Caps слово не рвут
            return
        if down(0x11) or down(0x12) or down(0x5B) or down(0x5C):
            self.word, self.last = "", None
            return
        window = user.GetForegroundWindow()
        if window != self.window:
            self.window, self.word, self.last = window, "", None
        if vk == 0x08:
            if self.last and not self.word and time.monotonic() - self.last[3] < 4:
                self.jobs.put(("back", *self.last[:3]))
            self.last, self.word = None, self.word[:-1]
            return
        self.last = None
        if vk in self.ENDS:
            self.end(self.ENDS[vk], window) if vk != 0x09 else setattr(self, "word", "")
            return
        state = (ctypes.c_char * 256)()
        if down(0x10):
            state[0x10] = b"\x80"
        if user.GetKeyState(0x14) & 1:
            state[0x14] = b"\x01"
        out = ctypes.create_unicode_buffer(8)
        layout = user.GetKeyboardLayout(user.GetWindowThreadProcessId(window, None))
        got = user.ToUnicodeEx(vk, scan, ctypes.cast(state, ctypes.c_char_p), out, 8, 4, layout)       # 4: не портить мёртвые клавиши
        if got == 1:
            self.letter(out.value[:1])
        else:
            self.word = ""

    def allowed(self, window, short=False):
        if system.MAC:
            return not any(v in system.front_app() for v in VAULTS)
        name = system.owner(window)
        if short:
            return bool(name) and not any(v in name for v in VAULTS) and not secret()
        if not name or any(name == s or name.startswith(s + "64") for s in SKIP):
            return False
        x, y, wide, high = system.rect(window)
        style = system.user.GetWindowLongW(window, -16)
        whole = not style & 0x00C00000 and wide >= system.user.GetSystemMetrics(0) and high >= system.user.GetSystemMetrics(1)
        return not whole and not secret()               # окно без рамки на весь экран — игра или фильм

    def fix(self):
        """Отдельный поток: перехват клавиш обязан отвечать мгновенно."""
        while True:
            job = self.jobs.get()
            if job is None:
                return
            try:
                if job[0] == "back":
                    _, was, now, end = job
                    self.leave.add(was.lower())
                    self.retype(len(now), was + end, "en" if re.search("[a-zA-Z]", was) else "ru")      # пробел человек стёр сам
                    continue
                if job[0] == "grow":
                    self.grow(*job[1:])
                    continue
                _, word, end, window = job
                made = judge(word)
                if not made or end == "\n" or not self.allowed(window):         # после Enter сообщение уже ушло
                    continue
                time.sleep(.02)
                if self.word or system.user.GetForegroundWindow() != window:    # человек уже печатает дальше: не мешаем
                    continue
                self.retype(len(word) + len(end), made + end, "ru" if re.search("[а-яёА-ЯЁ]", made) else "en")
                self.last = word, made, end, time.monotonic()
                self.fixed.emit(word, made)
            except Exception:
                continue                                # чужое окно закрылось на полпути: просто не исправили

    def grow(self, one, word, end, window):
        """Стереть сокращение и поставить полный текст."""
        time.sleep(.03)                             # последняя буква ещё идёт в окно
        if self.word or not self.allowed(window, True) or system.WINDOWS and system.user.GetForegroundWindow() != window:
            return
        self.busy = True
        try:
            for _ in range(typed(word) + len(end)):
                system.press("backspace") if system.MAC else (system.user.keybd_event(0x08, 0, 0, 0), system.user.keybd_event(0x08, 0, 2, 0))
            time.sleep(.03)
            self.expand(one, end)
            self.grown.emit(one["key"])
        finally:
            time.sleep(.05)
            self.busy, self.word = False, ""

    def retype(self, erase, text, lang):
        for _ in range(erase):
            system.user.keybd_event(0x08, 0, 0, 0)
            system.user.keybd_event(0x08, 0, 2, 0)
        time.sleep(.02)
        typer.put(text)
        self.switch(lang)

    @staticmethod
    def switch(lang):
        """Переключить раскладку окна, чтобы дальше печаталось правильно."""
        user, want = system.user, {"ru": 0x19, "en": 0x09}[lang]
        count = user.GetKeyboardLayoutList(0, None)
        have = (ctypes.c_void_p * count)()
        user.GetKeyboardLayoutList(count, have)
        found = next((h for h in have if h and h & 0x3FF == want), None)
        if found:
            user.PostMessageW(user.GetForegroundWindow(), 0x0050, 0, ctypes.c_ssize_t(found).value)
