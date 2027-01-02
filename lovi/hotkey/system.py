"""Действия с самой системой: окна, звук, экран, питание, файлы, ввод. Windows — через её API, без сторонних
программ; на Mac — то, что умеет osascript, остальное честно говорит «только Windows»."""
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from .. import roles
from .. import journal

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Trouble(Exception):
    """Шаг не получился: текст видит человек."""


def only_windows():
    if not WINDOWS:
        raise Trouble("этот шаг работает только в Windows")


def quiet(command, timeout=30):
    """Команда без чёрного окна. Возвращает (код, вывод)."""
    try:
        made = subprocess.run(command, capture_output=True, timeout=timeout, creationflags=HIDDEN)
    except FileNotFoundError:
        raise Trouble("в системе нет нужной команды") from None
    except subprocess.TimeoutExpired:
        raise Trouble("система не ответила вовремя") from None
    return made.returncode, made.stdout.decode("utf-8", "replace").strip()


def spoken(data):
    """Вывод консоли словами: одни программы пишут в UTF-8, другие в старой русской кодировке."""
    for code in ("utf-8", "cp866"):
        try:
            return data.decode(code).strip()
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace").strip()


def console(line, shell, folder, extra, limit=None):
    """Своя команда человека без чёрного окна. С limit — ждём и отдаём (код, вывод, ошибки), без него отпускаем жить самой."""
    env, note = {**os.environ, **extra}, None
    if not WINDOWS:
        call = ["sh", "-c", line]
    elif shell == "cmd":                        # строки подряд, как в .bat: файл сотрётся сам, когда команда закончит
        handle, note = tempfile.mkstemp(suffix=".cmd", prefix="lovi-")
        with os.fdopen(handle, "w", encoding="utf-8", newline="\r\n") as out:
            out.write("@echo off\nchcp 65001 >nul\n" + line + ('\n(goto) 2>nul & del "%~f0"\n' if limit is None else "\n"))
        call = ["cmd", "/d", "/c", note]
    else:
        call = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $OutputEncoding=[Text.Encoding]::UTF8\n" + line
                + "\nif ($LASTEXITCODE) { exit $LASTEXITCODE }"]
    try:
        if limit is None:
            subprocess.Popen(call, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=HIDDEN, start_new_session=not WINDOWS)
            return None
        run = subprocess.Popen(call, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=HIDDEN, start_new_session=not WINDOWS)
        try:
            out, bad = run.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            if WINDOWS:                         # вместе с тем, что команда успела запустить
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(run.pid)], capture_output=True, creationflags=HIDDEN)
            else:
                os.killpg(run.pid, signal.SIGKILL)
            run.communicate()
            raise Trouble("команда не закончилась вовремя, остановил") from None
        return run.returncode, spoken(out), spoken(bad)
    except FileNotFoundError:
        raise Trouble("в системе нет нужной команды") from None
    finally:
        if note and limit is not None:
            try:
                os.remove(note)
            except OSError:
                pass


def script(text):
    code, out = quiet(["osascript", "-e", text])
    if code:
        raise Trouble("macOS не дала это сделать: проверь «Универсальный доступ»")
    return out


def powershell(text, timeout=30):
    return quiet(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", text], timeout)


# --- окна -------------------------------------------------------------------------------
if WINDOWS:
    from ctypes import wintypes
    user, kernel, shell = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("shell32")
    ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class Rect(ctypes.Structure):
        _fields_ = [(n, wintypes.LONG) for n in ("left", "top", "right", "bottom")]

    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("whole", Rect), ("work", Rect), ("flags", wintypes.DWORD)]

    user.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = user.IsZoomed.argtypes = [wintypes.HWND]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(Rect)]
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.GetForegroundWindow.restype = user.GetWindow.restype = user.FindWindowW.restype = user.FindWindowExW.restype = wintypes.HWND
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.PostMessageW.argtypes = user.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.SendMessageW.restype = ctypes.c_ssize_t
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.MonitorFromWindow.argtypes, user.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], ctypes.c_void_p
    user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(Monitor)]
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def owner(window):
    """Имя программы окна без «.exe», строчными."""
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(window, ctypes.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ""
    try:
        name, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return os.path.splitext(os.path.basename(name.value))[0].lower() if kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)) else ""
    finally:
        kernel.CloseHandle(handle)


def windows():
    """[(окно, заголовок, программа)] — обычные видимые окна, верхние первыми."""
    only_windows()
    found = []

    def one(window, _):
        style = user.GetWindowLongW(window, -20)
        if user.IsWindowVisible(window) and not user.GetWindow(window, 4) and not style & 0x80:
            title = ctypes.create_unicode_buffer(300)
            if user.GetWindowTextW(window, title, 300):
                name = owner(window)
                if not (name == "explorer" and title.value == "Program Manager") and name not in ("textinputhost", "shellexperiencehost"):
                    found.append((window, title.value, name))
        return True
    user.EnumWindows(ENUM(one), 0)
    return found


_links = {}


def program(app):
    """Имя запущенной программы по файлу, ярлыку или названию: «Google Chrome.lnk» → «chrome»."""
    app = app.strip()
    if WINDOWS and app.lower().endswith(".lnk"):
        if app not in _links:
            from PySide6.QtCore import QFileInfo
            _links[app] = QFileInfo(app).symLinkTarget()
        app = _links[app] if _links[app].lower().endswith(".exe") else app
    return os.path.splitext(os.path.basename(app.replace("\\", "/")))[0].lower()


def matching(name):
    """Окна программы или с такими словами в заголовке."""
    name = program(name)
    listed = windows()
    return [w for w in listed if name and name in w[2]] or [w for w in listed if name and name in w[1].lower()]


def rect(window):
    box = Rect()
    user.GetWindowRect(window, ctypes.byref(box))
    return box.left, box.top, box.right - box.left, box.bottom - box.top


def screens():
    """Рабочие области мониторов слева направо: (x, y, ширина, высота)."""
    only_windows()
    found = []
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(Rect), wintypes.LPARAM)

    def one(monitor, *_):
        info = Monitor(size=ctypes.sizeof(Monitor))
        user.GetMonitorInfoW(monitor, ctypes.byref(info))
        w = info.work
        found.append((w.left, w.top, w.right - w.left, w.bottom - w.top))
        return True
    user.EnumDisplayMonitors(None, None, kind(one), 0)
    return sorted(found)


SPOTS = {"left": (0, 0, .5, 1), "right": (.5, 0, .5, 1), "top": (0, 0, 1, .5), "bottom": (0, .5, 1, .5), "full": (0, 0, 1, 1),
         "center": (.15, .1, .7, .8), "q1": (0, 0, .5, .5), "q2": (.5, 0, .5, .5), "q3": (0, .5, .5, .5), "q4": (.5, .5, .5, .5),
         "third1": (0, 0, 1 / 3, 1), "third2": (1 / 3, 0, 1 / 3, 1), "third3": (2 / 3, 0, 1 / 3, 1), "wide": (0, 0, 2 / 3, 1)}


def place(window, spot, screen=0):
    """Окно на место: половина, четверть, треть, весь экран выбранного монитора."""
    boxes = screens()
    x, y, wide, high = boxes[min(max(0, screen), len(boxes) - 1)]
    a, b, c, d = SPOTS.get(spot, SPOTS["full"])
    user.ShowWindow(window, 9)
    if spot == "full":
        user.SetWindowPos(window, None, x + 40, y + 40, wide - 80, high - 80, 0x14)
        user.ShowWindow(window, 3)
    else:
        user.SetWindowPos(window, None, round(x + a * wide), round(y + b * high), round(c * wide), round(d * high), 0x14)


def layout():
    """Где сейчас стоят окна: [[программа, начало заголовка, x, y, w, h, развёрнуто]]."""
    return [[name, title[:40], *rect(w), bool(user.IsZoomed(w))] for w, title, name in windows() if not user.IsIconic(w)]


def restore_layout(saved):
    """Вернуть окна на места. Возвращает, сколько нашлось."""
    left, done = windows(), 0
    for name, title, x, y, wide, high, big in reversed(saved):
        mine = [w for w in left if w[2] == name]
        one = next((w for w in mine if w[1][:40] == title), mine[0] if mine else None)
        if one is None:
            continue
        left.remove(one)
        user.ShowWindow(one[0], 9)
        user.SetWindowPos(one[0], None, x, y, wide, high, 0x14)
        if big:
            user.ShowWindow(one[0], 3)
        user.SetForegroundWindow(one[0])
        done += 1
    return done


def focus(window):
    """Поднять окно. Windows не даёт чужой программе забрать фокус просто так: Alt снимает этот запрет."""
    if user.IsIconic(window):
        user.ShowWindow(window, 9)
    user.keybd_event(0x12, 0, 0, 0)
    user.SetForegroundWindow(window)
    user.keybd_event(0x12, 0, 2, 0)


def front():
    only_windows()
    return user.GetForegroundWindow()


def front_mark():
    """Что сейчас впереди: номер окна в Windows, имя программы на Mac."""
    return int(front() or 0) if WINDOWS else front_app()


def front_app():
    """Mac: программа впереди, строчными."""
    return script('tell application "System Events" to get name of first application process whose frontmost is true').lower() if MAC else ""


def hide_apps():
    """Mac: спрятать всё, вернуть список спрятанного."""
    names = script('tell application "System Events" to get name of every application process whose visible is true and name is not "Finder"')
    script('tell application "System Events" to set visible of (every application process whose visible is true and name is not "Finder") to false')
    return [n.strip() for n in names.split(",") if n.strip() and "lovi" not in n.lower()]


def show_apps(names):
    for name in names:
        script(f'tell application "System Events" to set visible of application process {quoted(name)} to true')


def quoted(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def place_mac(spot, boxes, screen=0, app=""):
    """Mac: первое окно программы на место. boxes — рабочие области экранов из Qt."""
    x, y, wide, high = boxes[min(max(0, screen), len(boxes) - 1)]
    a, b, c, d = SPOTS.get(spot, SPOTS["full"])
    who = f"application process {quoted(app)}" if app else "first application process whose frontmost is true"
    script(f'tell application "System Events" to tell window 1 of ({who})\nset position to {{{round(x + a * wide)}, {round(y + b * high)}}}\n'
           f'set size to {{{round(c * wide)}, {round(d * high)}}}\nend tell')


def pin(window):
    """Поверх всех окон и обратно. True — закрепили."""
    on = not user.GetWindowLongW(window, -20) & 0x8
    user.SetWindowPos(window, wintypes.HWND(-1 if on else -2), 0, 0, 0, 0, 0x13)
    return on


def close(window):
    user.PostMessageW(window, 0x0010, 0, 0)     # вежливо: программа сама спросит про сохранение


def quit_app(name):
    """Mac: вежливо закрыть программу, она сама спросит про сохранение."""
    script(f"tell application {quoted(name)} to quit")


def processes():
    """Имена запущенных программ без «.exe», строчными."""
    return {name for _, name in _table()}


def roads():
    """{программа: путь к её файлу} для тех, кого Windows даёт рассмотреть: это программы человека, а не служебные."""
    if not WINDOWS:
        _, out = quiet(["ps", "-axo", "comm="])
        return {os.path.basename(line.strip()).lower(): line.strip() for line in out.splitlines() if line.strip().startswith("/")}
    found, here, there = {}, wintypes.DWORD(), wintypes.DWORD()
    kernel.ProcessIdToSessionId(os.getpid(), ctypes.byref(here))
    for pid, name in _table():
        if name in found or not kernel.ProcessIdToSessionId(pid, ctypes.byref(there)) or there.value != here.value:       # службы живут в своём сеансе
            continue
        handle = kernel.OpenProcess(0x1000, False, pid)
        if handle:
            road, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if kernel.QueryFullProcessImageNameW(handle, 0, road, ctypes.byref(size)):
                found[name] = road.value
            kernel.CloseHandle(handle)
    return found


def _table():
    """[(номер, имя)] всех процессов."""
    if WINDOWS:
        class Entry(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                        ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("base", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        snap, entry, names = kernel.CreateToolhelp32Snapshot(2, 0), Entry(size=ctypes.sizeof(Entry)), []
        more = kernel.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            names.append((entry.pid, os.path.splitext(entry.name)[0].lower()))
            more = kernel.Process32NextW(snap, ctypes.byref(entry))
        kernel.CloseHandle(snap)
        return names
    _, out = quiet(["ps", "-axo", "comm="])
    return [(0, os.path.basename(line.strip()).lower()) for line in out.splitlines() if line.strip()]


SACRED = {"explorer", "csrss", "wininit", "winlogon", "services", "lsass", "smss", "svchost", "dwm", "system", "lovi"} | roles.names()


def shut(names, hard=False, sleep=time.sleep, patience=6.0):
    """Закрыть программы совсем, вместе со значком у часов. Сначала вежливо: у кого окно закрылось, того снимаем и из памяти.
    У кого окно осталось, тот спрашивает о сохранении: его трогаем только при hard. Отдаёт [(имя, закрыта ли)]."""
    names = [n for n in dict.fromkeys(program(n) for n in names) if n and n not in SACRED]
    left = [n for n in names if n in processes()]
    told, until = {n for n in names if n not in left}, time.monotonic() + patience
    seen = lambda: {w[2] for w in windows()} if WINDOWS else set()
    if WINDOWS:
        for window, _, name in windows():
            if name in left:
                close(window)
    else:
        for name in left:
            quit_app(name)
    sleep(.8)
    while left:
        shown, late = seen(), time.monotonic() >= until
        for name in list(left):
            if name not in processes():
                left.remove(name)
            elif WINDOWS and name not in shown or late and hard:            # окна уже нет, осталась в трее
                kill(name)
                sleep(.2)
                if late or name not in processes():
                    left.remove(name)
                    told |= {name} if name not in processes() else set()
                continue
            else:
                continue
            told.add(name)
        if late:
            break
        if left:
            sleep(.3)
    return [(n, n in told) for n in names]


def kill(name):
    name = program(name)
    if not name or name in SACRED:
        raise Trouble("эту программу трогать нельзя: на ней держится Windows")
    if WINDOWS:
        quiet(["taskkill", "/F", "/IM", name + ".exe"])
    else:
        quiet(["pkill", "-ix", name])


# --- ввод -------------------------------------------------------------------------------
KEYS = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08,
        "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
        "down": 0x28, "printscreen": 0x2C, "play": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2, "mute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF,
        "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "backslash": 0xDC}


MAC_CODES = {"left": 123, "right": 124, "down": 125, "up": 126, "enter": 36, "tab": 48, "esc": 53, "space": 49, "backspace": 51, "delete": 117, "home": 115, "end": 119,
             "pageup": 116, "pagedown": 121, "plus": 24, "minus": 27, "comma": 43, "period": 47, "slash": 44, "backslash": 42}
MAC_CODES.update({f"f{n}": c for n, c in zip(range(1, 13), (122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111))})


def code_of(name):
    name = name.strip().lower()
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    if name[:1] == "f" and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x6F + int(name[1:])
    if name in KEYS:
        return KEYS[name]
    raise Trouble(f"не знаю клавишу «{name}»")


def media(name):
    """Кнопки плеера: play, next, prev."""
    if MAC:
        from ..touchpad import inject
        return inject.system().media(name)
    return press(name)


def press(combo):
    """«ctrl+shift+s» — нажать и отпустить."""
    parts = [p for p in combo.lower().replace(" ", "").split("+") if p]
    if MAC:
        names = {"ctrl": "command down", "win": "control down", "alt": "option down", "shift": "shift down"}
        mods, key = [names[p] for p in parts[:-1] if p in names], parts[-1]
        if len(key) != 1 and key not in MAC_CODES:
            raise Trouble(f"на Mac нет клавиши «{key}»")
        from ..dictate.keys import MAC_KEYS
        number = MAC_CODES.get(key, MAC_KEYS.get(key.upper()))     # по месту на клавиатуре: раскладка не важна
        if number is None:
            raise Trouble(f"на Mac нет клавиши «{key}»")
        return script(f'tell application "System Events" to key code {number}' + (f' using {{{", ".join(mods)}}}' if mods else ""))
    only_windows()
    codes = [code_of(p) for p in parts]
    for code in codes:
        user.keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        user.keybd_event(code, 0, 2, 0)


def hands_off(limit=2.0):
    """Подождать, пока человек отпустит Ctrl, Alt, Shift и Win: иначе наши нажатия смешаются с его клавишами."""
    if MAC:
        try:                                    # держат ли сейчас Shift, Control, Option или Command
            state = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices").CGEventSourceFlagsState
            state.restype, state.argtypes = ctypes.c_uint64, [ctypes.c_int]
            end = time.monotonic() + limit
            while time.monotonic() < end and state(1) & 0x1E0000:
                time.sleep(.02)
        except (OSError, AttributeError):
            time.sleep(.25)
        return
    if not WINDOWS:
        return
    end = time.monotonic() + limit
    while time.monotonic() < end and any(user.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
        time.sleep(.02)
    for code in (0x11, 0x12, 0x10):
        if user.GetAsyncKeyState(code) & 0x8000:
            user.keybd_event(code, 0, 2, 0)


def click(x, y, twice=False):
    only_windows()
    user.SetCursorPos(int(x), int(y))
    for _ in range(2 if twice else 1):
        user.mouse_event(2, 0, 0, 0, 0)
        user.mouse_event(4, 0, 0, 0, 0)


# --- звук: громкость и микрофон через Core Audio -----------------------------------------
class Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        a, b, c, d, e = text.split("-")
        super().__init__(int(a, 16), int(b, 16), int(c, 16), (ctypes.c_ubyte * 8)(*bytes.fromhex(d + e)))


def method(thing, place_, *kinds):
    """Метод COM-объекта по номеру в таблице."""
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[place_])
    return lambda *args: call(thing, *args)


def endpoint(mic, act):
    """Выполнить act(громкость) для главного динамика или микрофона."""
    only_windows()
    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx(None, 0)
    maker, device, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if ole.CoCreateInstance(ctypes.byref(Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1,
                                ctypes.byref(Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(maker)):
            raise Trouble("Windows не отдала управление звуком")
        if method(maker, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(1 if mic else 0, 1, ctypes.byref(device)):
            raise Trouble("микрофон не найден" if mic else "динамики не найдены")
        if method(device, 3, ctypes.POINTER(Guid), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                ctypes.byref(Guid("5CDF2C82-841E-4546-9722-0CF74078229A")), 1, None, ctypes.byref(volume)):
            raise Trouble("устройство занято")
        return act(volume)
    finally:
        for one in (volume, device, maker):
            if one:
                method(one, 2)()
        ole.CoUninitialize()


def set_volume(percent):
    share = max(0, min(100, float(percent))) / 100
    if MAC:
        return script(f"set volume output volume {round(share * 100)}")
    endpoint(False, lambda v: method(v, 7, ctypes.c_float, ctypes.c_void_p)(share, None))


def get_volume():
    if MAC:
        return int(script("output volume of (get volume settings)"))

    def act(v):
        value = ctypes.c_float()
        method(v, 9, ctypes.POINTER(ctypes.c_float))(ctypes.byref(value))
        return round(value.value * 100)
    return endpoint(False, act)


def muted(mic=False):
    if MAC and not mic:
        return script("output muted of (get volume settings)") == "true"

    def act(v):
        now = ctypes.c_int()
        method(v, 15, ctypes.POINTER(ctypes.c_int))(ctypes.byref(now))
        return bool(now.value)
    return endpoint(mic, act)


def set_mute(on=None, mic=False):
    """on: True, False или None — переключить. Возвращает, выключен ли звук теперь."""
    if MAC and not mic:
        want = not muted() if on is None else bool(on)
        script("set volume " + ("with" if want else "without") + " output muted")
        return want

    def act(v):
        now = ctypes.c_int()
        method(v, 15, ctypes.POINTER(ctypes.c_int))(ctypes.byref(now))
        want = not now.value if on is None else bool(on)
        method(v, 14, ctypes.c_int, ctypes.c_void_p)(int(want), None)
        return want
    return endpoint(mic, act)


# --- экран и вид системы -----------------------------------------------------------------
def registry(path, name, value=None):
    """Прочитать или записать число в HKCU."""
    only_windows()
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        if value is None:
            try:
                return winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                return None
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))


def tell_everyone(word):
    """Сказать программам, что настройка поменялась."""
    text = ctypes.create_unicode_buffer(word)
    user.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.cast(text, ctypes.c_void_p), 2, 300, None)


LOOK = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def theme_now():
    if MAC:
        return "dark" if script('tell application "System Events" to tell appearance preferences to get dark mode') == "true" else "light"
    return "dark" if registry(LOOK, "AppsUseLightTheme") == 0 else "light"


def theme(kind):
    """dark, light или switch. Возвращает, что стало."""
    if MAC:
        script('tell application "System Events" to tell appearance preferences to set dark mode to '
               + {"dark": "true", "light": "false"}.get(kind, "not dark mode"))
        return kind
    light = registry(LOOK, "AppsUseLightTheme")
    want = {"dark": 0, "light": 1}.get(kind, 0 if light in (None, 1) else 1)
    for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
        registry(LOOK, name, want)
    tell_everyone("ImmersiveColorSet")
    return "light" if want else "dark"


def bright_now():
    code, out = powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness")
    return int(out) if not code and out.isdigit() else None


def brightness(percent):
    only_windows()
    code, _ = powershell("$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
                         f"Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={max(0, min(100, int(percent)))}}} -ErrorAction Stop")
    if code:
        raise Trouble("яркость меняется только у экрана ноутбука")


def icons_seen():
    return icons("look")


def icons(show=None):
    """Значки рабочего стола: показать, спрятать или переключить. Возвращает, видны ли."""
    if MAC:
        code, said = quiet(["defaults", "read", "com.apple.finder", "CreateDesktop"])
        seen = code != 0 or said.lower() not in ("0", "false")      # настройки нет — значки видны
        if show == "look":
            return seen
        want = not seen if show is None else show
        if want != seen:
            quiet(["defaults", "write", "com.apple.finder", "CreateDesktop", "-bool", "true" if want else "false"])
            quiet(["killall", "Finder"])
        return want
    only_windows()
    view = user.FindWindowExW(user.FindWindowW("Progman", None), None, "SHELLDLL_DefView", None)
    behind = None
    while not view:                                 # с живыми обоями значки лежат в другом окне
        behind = user.FindWindowExW(None, behind, "WorkerW", None)
        if not behind:
            raise Trouble("рабочий стол не отвечает")
        view = user.FindWindowExW(behind, None, "SHELLDLL_DefView", None)
    seen = bool(user.IsWindowVisible(user.FindWindowExW(view, None, "SysListView32", None)))
    if show == "look":
        return seen
    if show is None or show != seen:
        user.SendMessageW(view, 0x0111, 0x7402, 0)
        return not seen
    return seen


NOTES = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"


def notices(on=None):
    """Всплывающие уведомления: включить, выключить, переключить. Возвращает, включены ли."""
    now = registry(NOTES, "ToastEnabled") in (None, 1)
    want = not now if on is None else bool(on)
    registry(NOTES, "ToastEnabled", int(want))
    return want


def wallpaper_now():
    if MAC:
        return script('tell application "System Events" to get picture of desktop 1')
    only_windows()
    name = ctypes.create_unicode_buffer(520)
    user.SystemParametersInfoW(0x73, 520, name, 0)
    return name.value


def wallpaper(path):
    if not os.path.isfile(path):
        raise Trouble("картинка для обоев не нашлась")
    if MAC:
        return script(f'tell application "System Events" to tell every desktop to set picture to "{path}"')
    only_windows()
    user.SystemParametersInfoW(20, 0, os.path.abspath(path), 3)


def projector(mode):
    only_windows()
    if mode not in ("internal", "clone", "extend", "external"):
        raise Trouble("не знаю такой режим экранов")
    quiet([os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "DisplaySwitch.exe"), "/" + mode])


# --- питание и порядок -------------------------------------------------------------------
def lock():
    if MAC:
        return quiet(["pmset", "displaysleepnow"])
    only_windows()
    user.LockWorkStation()


def screen_off():
    if MAC:
        return quiet(["pmset", "displaysleepnow"])
    only_windows()
    user.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)


PLANS = {"save": "a1841308-3541-4fab-bc81-f71556f20b4a", "normal": "381b4222-f694-41f0-9685-ff5bb260df2e", "max": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"}


def power(plan):
    only_windows()
    if quiet(["powercfg", "/setactive", PLANS[plan]])[0]:
        raise Trouble("такой схемы питания на этом компьютере нет")


def power_now():
    import re
    found = re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", quiet(["powercfg", "/getactivescheme"])[1].lower())
    return found[0] if found else None


def power_id(ident):
    quiet(["powercfg", "/setactive", ident])


def empty_bin():
    if MAC:
        return script('tell application "Finder" to empty trash')
    only_windows()
    shell.SHEmptyRecycleBinW(None, None, 7)


def to_bin(path):
    """В корзину, а не насовсем: любую ошибку сценария можно вернуть. Возвращает, где файл лежит теперь (или "")."""
    from PySide6.QtCore import QFile
    file = QFile(path)
    if not file.moveToTrash():
        raise Trouble(f"не убралось в корзину: {os.path.basename(path)}")
    now = file.fileName()
    return now if now and os.path.abspath(now) != os.path.abspath(path) else ""


def sweep_temp(days=2):
    """Временные файлы старше days дней. Занятые пропускаем. Возвращает, сколько байт освободили."""
    import tempfile
    home, old, freed = tempfile.gettempdir(), time.time() - days * 86400, 0
    for name in os.listdir(home):
        path = os.path.join(home, name)
        try:
            if os.path.getmtime(path) > old or "lovi" in name.lower():
                continue
            if os.path.isdir(path) and not os.path.islink(path):
                size = sum(os.path.getsize(os.path.join(at, f)) for at, _, files in os.walk(path) for f in files)
                shutil.rmtree(path)
            else:
                size = os.path.getsize(path)
                os.remove(path)
            freed += size
        except OSError:
            continue
    return freed


def restart_explorer():
    only_windows()
    quiet(["taskkill", "/F", "/IM", "explorer.exe"])
    time.sleep(.6)
    subprocess.Popen([os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "explorer.exe")])


def launch(target, args="", app=False):
    """Открыть программу, файл, папку или сайт так, как двойным щелчком."""
    if WINDOWS:
        try:
            os.startfile(target, arguments=args) if args else os.startfile(target)
        except OSError:
            raise Trouble(f"не открылось: {os.path.basename(target) or target}") from None
        return
    if quiet(["open", "-a", target, *([args] if args else [])] if MAC and app else ["open", target] if MAC else ["xdg-open", target])[0]:
        raise Trouble(f"не открылось: {os.path.basename(target) or target}")


def wake(road):
    """Снова открыть программу, свёрнутой: человек не просил её на экран."""
    if WINDOWS:
        try:
            os.startfile(road, "open", "", os.path.dirname(road), 7)
            return True
        except OSError:
            return False
    app = road.split(".app/")[0] + ".app" if ".app/" in road else road
    return not quiet(["open", "-g", app] if MAC else [road])[0]


def reveal(path):
    """Показать файл в папке, выделенным."""
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    elif MAC:
        quiet(["open", "-R", path])
    else:
        quiet(["xdg-open", os.path.dirname(path)])


def _extra(found):
    """К «Пуску» — ярлыки программ с рабочего стола и игры: один общий список."""
    from PySide6.QtCore import QFileInfo, QStandardPaths
    from . import games

    def target(path):
        return (QFileInfo(path).symLinkTarget() or path).replace("/", "\\").lower() if path.lower().endswith(".lnk") else path.lower()

    have = {target(path) for path in found.values()}

    def add(title, path, over=False):
        if target(path) in have:
            return
        if title not in found or over and found[title].lower().endswith(".url"):   # ярлык Steam меняем на сам exe
            found[title] = path
            have.add(target(path))

    desks = {QStandardPaths.writableLocation(QStandardPaths.DesktopLocation), os.path.join(os.environ.get("PUBLIC", ""), "Desktop")}
    for desk in filter(os.path.isdir, desks):
        for name in os.listdir(desk):
            path = os.path.join(desk, name)
            if name.lower().endswith(".lnk") and target(path).endswith(".exe"):
                add(os.path.splitext(name)[0], path)
    try:
        for title, exe in games.installed():
            add(title, exe, True)
    except Exception:      # noqa: BLE001 — из-за странной библиотеки список программ пропасть не должен
        journal.note()


def installed():
    """[(имя, ярлык или exe)]: меню «Пуск», рабочий стол и игры — чтобы программу выбирали из списка, а не искали exe."""
    found = {}
    if WINDOWS:
        for root in (os.environ.get("PROGRAMDATA", ""), os.environ.get("APPDATA", "")):
            for at, _, files in os.walk(os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs")):
                for name in files:
                    stem, ext = os.path.splitext(name)
                    if ext.lower() in (".lnk", ".url") and not any(w in stem.lower() for w in ("uninstall", "удал", "readme", "help", "справк")):
                        found.setdefault(stem, os.path.join(at, name))
        _extra(found)
    elif MAC:
        for root in ("/Applications", "/System/Applications", os.path.expanduser("~/Applications")):
            if os.path.isdir(root):
                found.update({name[:-4]: os.path.join(root, name) for name in os.listdir(root) if name.endswith(".app")})
    return sorted(found.items(), key=lambda one: one[0].lower())
