"""Сторож раскладки: «ghbdtn» само становится «привет». Включает его только человек.

Тем же слухом живут сокращения: «=адрес» разворачивается в полный адрес. В памяти живут текущее слово и шесть перед ним, в сеть не уходит ничего. Поля паролей, терминалы, редакторы кода и игры
пропускаем. Backspace сразу после исправления возвращает как было, и слово ложится в белый список: он один и хранится на диске."""
import ctypes
import queue
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from ..dictate import typer
from . import spell, system
from .short import match, typed
from .spell import correct, flip, judge, look_back, often, plain, tongue, typo, worth  # noqa: F401  отсюда их берут страница и проверки

HANGS = ("capcut", "jianyingpro")      # зависают, когда их читают и правят снаружи: не трогаем вовсе
SKIP = (*HANGS, "windowsterminal", "cmd", "powershell", "pwsh", "conhost", "code", "pycharm", "idea", "devenv", "sublime_text", "putty", "mstsc", "keepass", "bitwarden", "1password", "notepad++")
MAC_SKIP = ("com.apple.terminal", "iterm2", "dev.warp", "alacritty", "kitty", "com.microsoft.vscode", "jetbrains", "com.apple.dt.xcode",
            "sublimetext", "com.microsoft.rdc", "1password", "bitwarden", "keepass", "lastpass", "keychainaccess", "com.apple.passwords", "capcut")
VAULTS = ("keepass", "bitwarden", "1password", "lastpass")    # здесь молчат и сокращения
def field():
    """Поле под курсором: (пароль ли это, место ли это для текста). None — узнать не вышло."""
    try:
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, 0)
        maker, thing = ctypes.c_void_p(), ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1,
                                ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")), ctypes.byref(maker)):
            return None, None
        try:
            for _ in range(2):                                              # поле только что сменилось: переспросить один раз
                if not system.method(maker, 8, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(thing)) and thing:
                    break
                time.sleep(.01)
            else:
                return None, None
            answers = []
            for name in (30019, 30003):
                answer = (ctypes.c_ubyte * 24)()                            # VARIANT
                failed = system.method(thing, 10, ctypes.c_int, ctypes.c_void_p)(name, ctypes.byref(answer))
                answers.append(None if failed else int.from_bytes(bytes(answer[8:12]), "little"))
            return None if answers[0] is None else bool(answers[0] & 0xFFFF), None if answers[1] is None else answers[1] in (50004, 50030)
        finally:
            for one in (thing, maker):
                if one:
                    system.method(one, 2)()
    except (OSError, AttributeError):
        return None, None


def secret():
    """Стоит ли курсор в поле пароля. Не удалось узнать — считаем, что да: лучше промолчать."""
    return field()[0] is not False


class Board:
    """Клавиатура Windows: что нажато, что написано, как напечатать своё. В тестах вместо неё подделка."""
    LANGS = {"ru": 0x19, "en": 0x09, "kk": 0x3F}

    def __init__(self):
        self.user = system.user

    def down(self, vk):
        return bool(self.user.GetAsyncKeyState(vk) & 0x8000)

    def front(self):
        return self.user.GetForegroundWindow()

    def program(self, window):
        """Имя программы, которой принадлежит окно."""
        return system.owner(window)

    def focus(self):
        """Окно, куда на самом деле идёт ввод: у многих программ это не главное окно."""
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("active", wintypes.HWND), ("focus", wintypes.HWND), ("capture", wintypes.HWND), ("menu", wintypes.HWND),
                        ("move", wintypes.HWND), ("caret", wintypes.HWND), ("rect", wintypes.RECT)]
        info, window = Info(), self.front()
        info.size = ctypes.sizeof(info)
        found = self.user.GetGUIThreadInfo(self.user.GetWindowThreadProcessId(window, None), ctypes.byref(info))
        return info.focus if found and info.focus else window

    def layouts(self):
        count = self.user.GetKeyboardLayoutList(0, None)
        have = (ctypes.c_void_p * max(1, count))()
        self.user.GetKeyboardLayoutList(count, have)
        return [h for h in have if h]

    def of(self, lang):
        return next((h for h in self.layouts() if h & 0x3FF == self.LANGS[lang]), None)

    def held(self):
        """Shift и Caps Lock сейчас: от них зависит, какая выйдет буква."""
        return self.down(0x10), bool(self.user.GetKeyState(0x14) & 1)

    def sign(self, vk, scan, shift, caps, layout=None):
        """Какой знак даёт клавиша. Пусто — никакого, None — клавиша не печатает."""
        state = (ctypes.c_char * 256)()
        if shift:
            state[0x10] = b"\x80"
        if caps:
            state[0x14] = b"\x01"
        out = ctypes.create_unicode_buffer(8)
        layout = layout or self.user.GetKeyboardLayout(self.user.GetWindowThreadProcessId(self.focus(), None))
        got = self.user.ToUnicodeEx(vk, scan, ctypes.cast(state, ctypes.c_char_p), out, 8, 4, layout)       # 4: не портить мёртвые клавиши
        return out.value[:1] if got == 1 else None

    def tap(self, vk, with_=()):
        for one in with_:
            self.user.keybd_event(one, 0, 0, 0)
        self.user.keybd_event(vk, 0, 0, 0)
        self.user.keybd_event(vk, 0, 2, 0)
        for one in reversed(with_):
            self.user.keybd_event(one, 0, 2, 0)

    def erase(self, count):
        for _ in range(count):
            self.tap(0x08)

    def put(self, words):
        typer.put(words)

    def switch(self, lang):
        """Переключить раскладку окна, чтобы дальше печаталось правильно."""
        found = self.of(lang)
        if found:
            for window in {self.focus(), self.front()}:
                self.user.PostMessageW(window, 0x0050, 0, ctypes.c_ssize_t(found).value)

    def current(self):
        """Раскладка окна, куда идёт ввод: ru, en, kk или пусто."""
        now = self.user.GetKeyboardLayout(self.user.GetWindowThreadProcessId(self.focus(), None)) or 0
        return next((k for k, v in self.LANGS.items() if now & 0x3FF == v), "")

    def playing(self):
        """Игра на весь экран."""
        state = ctypes.c_int()
        try:
            return not ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) and state.value == 3
        except (OSError, AttributeError):
            return False


class Guard(QObject):
    """Слушает слово, пока человек его печатает, и на пробеле решает, той ли раскладкой оно набрано.

    Нашлось, что исправить: клавиши человека на эти 20–60 мс придерживаем, правим слово и отпускаем их уже в верной раскладке.
    Поэтому быстрая печать не мешает правке, а Enter уходит с исправленным словом."""
    fixed = Signal(str, str)            # было, стало
    bare = Signal(str, str)             # исправили без накладки: показать каплю
    grown = Signal(str)                 # развернули сокращение
    returned = Signal(str)              # человек вернул слово клавишей Backspace
    spared = Signal(str)                # вернул то же слово второй раз: запоминаем, больше не трогаем
    learned = Signal(str)               # незнакомое слово набрали трижды: похоже, оно своё
    TWICE, USUAL = .35, 3               # секунд между двумя Shift; сколько раз набрать слово, чтобы оно стало своим
    ENDS = {0x20: " ", 0x0D: "\n", 0x09: "\t"}
    TAIL = 4                            # короче этого набранное после щелчка или стирания само не правим: вдруг это конец слова
    WHOLE = 6                           # с такой длины опечатку чиним и в первом слове после щелчка или смены окна
    LONG = .7                           # дольше этого клавиши не держим ни при каких обстоятельствах
    REHOOK = 30                         # раз во столько секунд ставим перехват клавиш заново
    LOCKS = (0x10, 0xA0, 0xA1, 0x14)    # Shift и Caps слово не рвут
    RUDE = (0x11, 0x12, 0x5B, 0x5C, 0xA2, 0xA3, 0xA4, 0xA5)

    def __init__(self, parent=None, board=None):
        super().__init__(parent)
        self.thread, self.thread_id, self.on = None, 0, False
        self.word, self.window, self.last = "", None, None      # last: (было, стало, чем кончилось, когда)
        self.dead = False               # впереди программа, которую не трогаем вовсе (HANGS)
        self.leave = set()              # белый список
        self.trail = []                 # до шести слов подряд перед текущим
        self.loose = False              # что стоит перед курсором, неизвестно: первое слово может быть хвостом чужого
        self.line, self.turn = [], None   # все слова с начала фразы, как они на экране; что сейчас переворачиваем
        self.flipkey, self.typos, self.learn = "shift", False, False
        self.apps, self.mode, self.seen = {}, "", {}               # программа → off или calm; незнакомые слова только в памяти
        self.undone, self.again = set(), False      # что уже раз вернули; пишут ли заново уже сосчитанное слово
        self.choose, self.tapped, self.clean = None, 0.0, False    # кто перевернёт выделенное; когда отпустили Shift; был ли он один
        self.pressed = 0.0          # когда в последний раз слышали клавишу
        self.jobs = queue.Queue()
        self.layout, self.short, self.expand = True, [], None       # чинить ли раскладку; сокращения и кто их вставляет
        self.veil = None                # накладка с анимацией: снимает слово до и после правки
        self.busy = False               # печатаем сами сокращение
        self.ear, self.retry = None, None       # перехват на Mac и повтор, пока нет доступа
        self.board = board
        self.kazakh = False             # есть ли у человека казахская раскладка
        self.known, self.asked = None, 0.0          # что знаем про поле: (можно ли править, точно ли не пароль); когда спрашивали
        self.ready = threading.Event()
        self.hold, self.since, self.held, self.eaten = False, 0.0, [], set()

    def start(self):
        if self.on or not (system.WINDOWS or system.MAC):
            return self.on
        self.on = True
        self.jobs = queue.Queue()
        if system.MAC:
            return self.listen_mac()
        self.board = self.board or Board()
        self.hold, self.held, self.eaten = False, [], set()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        threading.Thread(target=self.fix, daemon=True).start()
        threading.Thread(target=lambda: (spell.data(), spell.shaky(), spell.stems()), daemon=True).start()      # словари заранее, чтобы первое слово не ждало
        return True
    def stop(self):
        self.on, self.word, self.last = False, "", None
        if self.retry:
            self.retry.stop()
            self.retry = None
        self.jobs.put(None)
        if self.ear:
            self.ear.stop()
            self.ear = None
        if self.thread_id:
            system.user.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
        self.thread, self.thread_id = None, 0

    def listen_mac(self):
        """Mac: тот же разбор, что на Windows, только клавиши приходят из mackeys."""
        from .. import mackeys
        self.board = self.board or mackeys.Board()
        self.hold, self.held, self.eaten = False, [], set()
        self.ear = mackeys.Tap((mackeys.KEY_DOWN, mackeys.KEY_UP, mackeys.FLAGS, 1, 3), self.mac_event)
        if not self.ear.start():                    # нет «Универсального доступа»: в другой раз попробуем заново
            self.ear, self.on = None, False
            from ..touchpad import inject
            inject.system().ask()                   # системная просьба дать доступ; macOS показывает её один раз
            self.retry = QTimer(self)
            self.retry.setSingleShot(True)
            self.retry.timeout.connect(self.start)
            self.retry.start(3000)                  # дали доступ — заработает само, без перезапуска
            return False
        threading.Thread(target=self.fix, daemon=True).start()
        threading.Thread(target=lambda: (spell.data(), spell.shaky(), spell.stems()), daemon=True).start()
        return True

    def mac_event(self, kind, event):
        """True — нажатие придержать."""
        from .. import mackeys
        if kind not in (mackeys.KEY_DOWN, mackeys.KEY_UP, mackeys.FLAGS):
            self.clicked()
            return False
        number = mackeys.code(event)
        vk = mackeys.vk_of(number)
        if kind == mackeys.FLAGS:
            if number == 57:                        # Caps Lock приходит одним событием
                return self.heard(vk, number)
            if not mackeys.pressed(number, mackeys.flags(event)):
                return self.lifted(vk)
            self.heard(vk, number)
            return False                            # модификаторы не придерживаем никогда: застрянут
        return self.heard(vk, number) if kind == mackeys.KEY_DOWN else self.lifted(vk)

    def clicked(self):
        """Щелчок: курсор уже в другом месте."""
        self.forget()
        self.known, self.clean = None, False

    def name(self, window):
        return self.board.program(window) if system.MAC else system.owner(window)

    def letter(self, sign):
        """Ещё одна буква. Сокращение со знаком разворачивается сразу."""
        if not self.word and self.layout and (system.WINDOWS or system.MAC) and (self.known is None or time.monotonic() - self.asked > 3):
            self.ask()
        self.word = (self.word + sign)[-40:] if sign.isprintable() else ""
        if self.short and self.word:
            found = match(self.word, self.short)
            if found:
                word, self.word, self.line, self.loose = self.word, "", [], True
                self.jobs.put(("grow", found, word, "", self.window))

    def ask(self):
        """Слово начинается: заранее узнать, что это за поле. К концу слова ответ уже готов."""
        self.known, self.asked = None, time.monotonic()
        self.ready.clear()
        self.jobs.put(("peek", self.window))

    def end(self, sign, window):
        """Слово кончилось. True — есть что исправить, клавишу придержать."""
        word, self.word = self.word, ""
        loose, self.loose = self.loose, False
        prev = self.line[-1] if self.line else ""         # слово перед этим: по нему видно, начало ли это предложения
        again, self.again = self.again, False
        if sign == " " and word:
            self.line = [*self.line, word][-40:]
        elif sign != " ":
            self.line = []
        if not word:
            self.trail = []
            return False
        found = match(word, self.short, True) if self.short and sign == " " else None
        trail, self.trail = self.trail, []
        if found:
            self.line = []                              # на экране теперь не то, что печатали
            self.jobs.put(("grow", found, word, sign, window))
            return False
        if sign == " ":
            self.trail = [*trail, word][-6:]
        if not self.layout or not (system.WINDOWS or system.MAC) or getattr(self.parent(), "trying", False) or plain(word) in self.leave:       # в поле пробы LOVI правит сама
            return False
        if self.known is not None and not self.known[0]:
            return False
        # «циф|фв»: это не слово, а его конец. С заглавной хвост не начинается: «Nen» → «Тут» правим и сразу после щелчка
        letters = sum(c.isalpha() for c in word)
        if loose and letters < self.TAIL and not (letters == 3 and word[:1].isupper() and word[1:].islower()):
            return False
        calm = self.mode == "calm"                      # «осторожно»: правим только то, в чём уверены
        made = correct(word, self.kazakh, trail[-1] if trail else "", (.5 if sign != " " else 0.0) + (1.6 if calm else 0))
        if not made and self.typos and not calm and sign != "\t":
            start = not loose and (not prev or prev.endswith((".", "!", "?", "…")))
            fixed = typo(word, self.kazakh, .3 if sign == "\n" else 0.0, start=start,
                         before=() if loose else self.line[:-1] if sign == " " else self.line)     # Enter отправит сразу: нужна уверенность чуть повыше
            # после щелчка это может быть хвост чужого слова: берём только длинное слово с той же первой буквой
            if fixed and loose and (sum(c.isalpha() for c in word) < self.WHOLE or fixed[0].lower() != word[0].lower()):
                fixed = None
            made, trail = (fixed, False) if fixed else None, [] if fixed else trail
        if not made:
            if self.learn and not loose and not again and sign == " " and self.known is not None and self.known[1]:
                self.meet(word)
            return False
        self.jobs.put(("fix", word, made, trail, sign, window))
        return True

    def meet(self, word):
        """Незнакомое слово. На диск не пишем ничего: третий раз — и оно уходит в белый список, где его видно."""
        low = worth(word)
        if not low or low in self.leave:
            return
        self.seen[low] = self.seen.get(low, 0) + 1
        if len(self.seen) > 300:
            del self.seen[next(iter(self.seen))]
        if self.seen.get(low, 0) >= self.USUAL:
            del self.seen[low]
            self.leave.add(low)
            self.learned.emit(low)

    def forget(self):
        """Курсор в другом месте: что перед ним, больше не знаем."""
        self.word, self.last, self.trail, self.line, self.turn, self.loose = "", None, [], [], None, True
        self.again = False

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
            if code >= 0:
                info = ctypes.cast(l, ctypes.POINTER(Info)).contents
                if not info.flags & 0x10:               # свои же нажатия не слушаем
                    try:
                        if self.heard(info.vk, info.scan) if w in (0x100, 0x104) else self.lifted(info.vk):
                            return 1
                    except Exception:                   # ошибка здесь не должна стоить человеку нажатия
                        self.word = ""
            return user.CallNextHookEx(None, code, w, l)

        def mouse(code, w, l):
            if code >= 0 and w in (0x201, 0x204):
                self.clicked()
            return user.CallNextHookEx(None, code, w, l)
        self.kept = kind(key), kind(mouse)
        hooks = self.hook(user)
        user.SetTimer(None, 0, self.REHOOK * 1000, None)
        message = wintypes.MSG()
        while self.on and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0113 and not self.hold:        # таймер
                hooks = self.rehook(user, hooks)
        for hook in hooks:
            if hook:
                user.UnhookWindowsHookEx(hook)

    def hook(self, user):
        """Встать на клавиатуру и мышь."""
        return [user.SetWindowsHookExW(13, self.kept[0], None, 0), user.SetWindowsHookExW(14, self.kept[1], None, 0)]

    def rehook(self, user, old):
        """Windows молча снимает перехват, если тот однажды ответил с опозданием (компьютер подвис), и правка замолкает до перезапуска.
        Поэтому время от времени встаём заново: сначала новый, потом убираем старый, чтобы не пропустить ни одной клавиши."""
        new = self.hook(user)
        keep, drop = (new, old) if all(new) else (old, new)
        for one in drop:
            if one:
                user.UnhookWindowsHookEx(one)
        if self.word and time.monotonic() - self.pressed > self.REHOOK:     # недописанное слово давно молчит: ему больше не верим
            self.forget()
        return keep

    def lifted(self, vk):
        """Клавишу отпустили. Нажатие придержали — и отпускание не пропускаем."""
        if vk in (0x10, 0xA0, 0xA1):
            now, alone = time.monotonic(), self.clean
            self.clean = False
            if alone and self.flipkey == "shift" and now - self.tapped < self.TWICE:
                self.tapped = 0.0
                self.ask_flip()
            else:
                self.tapped = now if alone else 0.0
        if vk in self.eaten:
            self.eaten.discard(vk)
            return True
        return False

    def heard(self, vk, scan):
        """Нажали клавишу. True — придержать: её напечатаем сами, когда исправим слово."""
        board = self.board
        if vk in self.LOCKS:
            self.clean = vk != 0x14
            return False
        self.clean, self.tapped, self.pressed = False, 0.0, time.monotonic()
        if vk == 0x13 and self.flipkey == "pause" and self.layout and not any(board.down(k) for k in (0x11, 0x12, 0x5B, 0x5C)):
            self.eaten.add(vk)
            self.ask_flip()
            return True
        rude = any(board.down(k) for k in (0x11, 0x12, 0x5B, 0x5C))
        if self.hold and vk not in self.RUDE:
            if time.monotonic() - self.since < self.LONG:
                self.held.append((vk, scan, *board.held(), tuple(k for k in (0x11, 0x12, 0x5B) if board.down(k))))
                self.eaten.add(vk)
                return True
            self.hold = False
        if rude or vk in self.RUDE:
            self.forget()
            return False
        window = board.front()
        if window != self.window:
            self.forget()
            self.window, self.known = window, None
            program = getattr(board, "program", None)
            self.dead = bool(program) and program(window).startswith(HANGS)
        if self.dead:                   # CapCut: даже раскладку и поле у него не спрашиваем
            return False
        if vk == 0x08:
            if self.last and not self.word and time.monotonic() - self.last[3] < 4:
                was, now = self.last[:2]
                self.jobs.put(("back", *self.last[:3]))
                self.trail, self.line = [], [*self.line[:-len(now.split())], *was.split()]
            elif not self.word and self.line:           # стёрли пробел: снова пишут прошлое слово, а не новое
                self.word, self.line, self.trail = self.line[-1] + " ", self.line[:-1], self.trail[:-1]
                self.again = True
            elif not self.word:                         # стирают то, чего мы не видели
                self.trail, self.loose = [], True
            self.turn = None
            self.last, self.word = None, self.word[:-1]
            return False
        self.last = self.turn = None
        if vk in self.ENDS:
            if not self.end(self.ENDS[vk], window):
                if vk == 0x09:
                    self.known, self.trail = None, []           # Tab: курсор ушёл в другое поле
                return False
            self.held = [(vk, scan, *board.held(), ())]
            self.hold, self.since = True, time.monotonic()
            self.eaten.add(vk)
            return True
        sign = board.sign(vk, scan, *board.held())
        if sign:
            self.letter(sign)
        else:
            self.forget()
        return False

    # --- перевернуть самому ---
    def ask_flip(self):
        """Нажали клавишу «Перевернуть»: слово, ещё раз — вся фраза, ещё раз — как было."""
        if not self.layout or self.hold or not (system.WINDOWS or system.MAC) or getattr(self.parent(), "trying", False):
            return
        self.hold, self.since, self.held = True, time.monotonic(), []
        self.jobs.put(("flip", self.window))

    @staticmethod
    def whole(line, word):
        return "".join(w + " " for w in line) + word

    def do_flip(self, window):
        full = self.whole(self.line, self.word)
        if not full.strip() or self.board.front() != window:
            self.release(None)
            if self.choose:                             # перед курсором ничего не знаем: может, текст выделен
                self.choose()
            return
        if self.known is not None and not self.known[0] and self.mode != "off":      # поле пароля и прочие закрытые места
            return
        turn = self.turn
        if turn is None or turn["now"] != full or time.monotonic() - turn["at"] > 5:
            turn = {"was": full, "step": 0}
        words, tail = turn["was"].split(), " " if turn["was"].endswith(" ") else ""
        ways = [" ".join([*words[:-1], flip(words[-1], self.kazakh)]) + tail, flip(turn["was"], self.kazakh), turn["was"]]
        if len(words) == 1:
            del ways[1]
        made = ways[turn["step"] % len(ways)]
        same = 0
        while same < min(len(made), len(full)) and made[same] == full[same]:
            same += 1
        self.board.erase(len(full) - same)
        time.sleep(.012)
        self.board.put(made[same:])
        lang = tongue(made.split()[-1]) or "en"
        self.board.switch(lang)
        limit = time.monotonic() + .25
        while self.board.current() != lang and time.monotonic() < limit:
            time.sleep(.004)
        parts = made.split(" ")
        self.line, self.word, self.trail, self.last = parts[:-1], parts[-1], [], None
        self.turn = {"was": turn["was"], "step": turn["step"] + 1, "now": made, "at": time.monotonic()}
        self.release(lang)
        old, new = full[same:].strip() or words[-1], made[same:].strip() or made.split()[-1]
        self.fixed.emit(old, new)
        self.bare.emit(old, new)

    def allowed(self, window, short=False):
        if system.MAC:
            if short:
                name = self.name(window)
                return bool(name) and not any(v in name for v in VAULTS) and not self.secure()
            return self.look(window)[0]
        if short:
            name = system.owner(window)
            return bool(name) and not any(v in name for v in (*VAULTS, *HANGS)) and not secret()
        return self.look(window)[0]

    def look(self, window):
        """(можно ли править, точно ли это не пароль)."""
        if system.MAC:
            name, bundle = self.name(window), self.board.bundle(window)
            if not name or any(s in bundle for s in MAC_SKIP) or any(v in name for v in VAULTS) or self.secure():
                return False, False
            return True, True
        name = system.owner(window)
        if not name or any(name == s or name.startswith(s + "64") for s in SKIP) or self.board.playing():
            return False, False
        hidden, words = field()
        x, y, wide, high = system.rect(window)
        whole = not system.user.GetWindowLongW(window, -16) & 0x00C00000 and wide >= system.user.GetSystemMetrics(0) and high >= system.user.GetSystemMetrics(1)
        if whole and not words:                         # на весь экран и без поля для текста: игра или фильм
            return False, False
        return hidden is not True, hidden is False

    def secure(self):
        from .. import mackeys
        return mackeys.secure_input()

    def fix(self):
        """Отдельный поток: перехват клавиш обязан отвечать мгновенно."""
        while True:
            job = self.jobs.get()
            if job is None:
                return
            try:
                getattr(self, "do_" + job[0])(*job[1:])
            except Exception:
                continue                                # чужое окно закрылось на полпути: просто не исправили
            finally:
                if self.hold and job[0] in ("fix", "flip"):
                    self.release(None)

    def do_peek(self, window):
        self.kazakh = self.board.of("kk") is not None
        self.mode = self.apps.get(self.name(window), "") if self.apps else ""
        self.known = (False, False) if self.mode == "off" else self.look(window)
        self.ready.set()
        if self.veil is not None and self.known[0]:
            self.veil.warm()

    def do_grow(self, *job):
        self.grow(*job)

    def do_back(self, was, now, end):
        """Backspace сразу после правки: вернуть как было. В белый список слово идёт только со второго раза: один Backspace
        часто значит «хочу поставить запятую», и так в список набирались опечатки."""
        for one in was.split():
            if any(c.isalpha() for c in one):
                low = plain(one)
                self.returned.emit(low)
                if low in self.undone and len(low) > 1:
                    self.undone.discard(low)
                    self.leave.add(low)
                    self.spared.emit(low)
                else:
                    self.undone.add(low)
        self.board.erase(len(now))                      # пробел человек стёр сам
        time.sleep(.01)
        self.board.put(was + end)
        self.board.switch(tongue(was.split()[-1]) or "en")

    def do_fix(self, word, found, trail, end, window):
        """Исправить слово и те, что перед ним. Клавиши человека в это время придержаны."""
        if self.known is None:                          # «peek» стоит в этой же очереди раньше, значит, ответа не вышло
            self.known = self.look(window)
        good, sure = self.known
        if not good or end != " " and not sure or self.board.front() != window:      # Enter отправит сразу: правим, только если это точно не пароль
            return self.release(None)
        made, caps = found
        before = [] if caps and tongue(made) == tongue(word) else look_back(trail, word, self.leave, self.kazakh)
        was, now = " ".join([a for a, _ in before] + [word]), " ".join([b for _, b in before] + [made])
        lang = tongue(made) or "ru"
        if lang == "ru" and self.kazakh and not often(plain(made), "ru") and often(plain(made), "kk"):
            lang = "kk"
        if self.veil is not None:
            self.veil.spot = None
        shot = self.veil.before(was, now) if self.veil is not None and end == " " else None
        if shot and self.board.front() != window:
            self.veil.drop_.emit()
            return self.release(None)
        self.board.erase(len(was))
        time.sleep(.012)
        self.board.put(now)
        place = self.veil.wait(now) if shot else None
        if tongue(word) != lang:
            self.board.switch(lang)
            limit = time.monotonic() + .25               # программа переключается не сразу: до этого буквы человека придерживаем
            while self.board.current() != lang and time.monotonic() < limit:
                time.sleep(.004)
        if caps and self.board.held()[1]:
            self.board.tap(0x14)
        many = len(was.split())
        if end == " " and len(self.line) >= many:
            self.line = [*self.line[:-many], *now.split()]
        alone = self.release(lang, caps)
        missed = shot and self.veil.after(shot, now, place) is False    # новое слово не нашли: пусть будет хотя бы капля
        self.trail = []
        if alone and end == " ":
            self.last = was, now, end, time.monotonic()
        self.fixed.emit(was, now)
        if not shot or missed:
            self.bare.emit(was, now)

    def release(self, lang, caps=False):
        """Отпустить придержанные клавиши по порядку. lang — в какой раскладке их печатать, None — как были. True — была только та, что кончила слово."""
        board, layout, count = self.board, self.board.of(lang) if lang else None, 0
        while True:
            if not self.held:
                self.hold = False
                if not self.held:                       # между проверкой и отпусканием человек мог успеть нажать ещё
                    return count == 1
            vk, scan, shift, locked, rude = self.held.pop(0)
            count += 1
            sign = None if rude or vk in (0x08, 0x0D, 0x09, 0x1B) else board.sign(vk, scan, shift, locked and not caps, layout)
            if sign:
                board.put(sign)
                self.word = "" if sign == " " else self.word + sign
            else:
                board.tap(vk, [k for k in (0x10,) * shift + rude if not board.down(k)])
                self.word = self.word[:-1] if vk == 0x08 else ""

    def grow(self, one, word, end, window):
        """Стереть сокращение и поставить полный текст."""
        time.sleep(.03)                             # последняя буква ещё идёт в окно
        if self.word or not self.allowed(window, True) or (system.WINDOWS and system.user.GetForegroundWindow() != window) \
                or (system.MAC and self.board.front() != window):
            return
        self.busy = True
        try:
            if system.MAC:
                self.board.erase(typed(word) + len(end))
            else:
                for _ in range(typed(word) + len(end)):
                    system.user.keybd_event(0x08, 0, 0, 0)
                    system.user.keybd_event(0x08, 0, 2, 0)
            time.sleep(.03)
            self.expand(one, end)
            self.grown.emit(one["key"])
        finally:
            time.sleep(.05)
            self.busy, self.word = False, ""
