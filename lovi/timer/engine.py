"""Timer: отбой по таймеру (выключить, сон, перезагрузить) и «Не спать».

Один общий таймер на всю программу: окно инструмента и чат LOVI AI управляют им же.
Отбой идёт и когда окно инструмента закрыто. За минуту до конца — предупреждение
с отменой и «+10 минут». «Не спать» держит систему (и, по желанию, экран) бодрой."""
import os
import subprocess
import sys
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .. import after
from .. import journal

ACTS = {"off": ("Выключить", "выключу", "Выключу", "Выключаю компьютер"),
        "sleep": ("Сон", "усыплю", "Усыплю", "Усыпляю компьютер"),
        "restart": ("Перезагрузить", "перезагружу", "Перезагружу", "Перезагружаю компьютер")}
WHENS = (("in", "Через"), ("at", "Ко времени"), ("after", "После задачи"))
DURATIONS = (30, 60, 120, 240, 0)   # минуты «Не спать»; 0 — пока не выключат
WARN = 60.0                          # за сколько секунд предупреждать
GRACE = 60.0                         # после задачи ждём ещё минуту: вдруг начнётся следующая
LIMIT = 300                          # таймер не длиннее 5 часов


def restart_command(platform=sys.platform):
    if platform == "darwin":
        return ["osascript", "-e", 'tell application "System Events" to restart']
    if platform == "win32":
        return ["shutdown", "/r", "/t", "0"]
    return ["systemctl", "reboot"]


def perform(act):
    """Выполнить действие отбоя. False, если система отказала."""
    if act in ("off", "sleep"):
        return after.system(act)
    try:
        hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.run(restart_command(), capture_output=True, timeout=20,
                              creationflags=hidden).returncode == 0
    except Exception:
        return False


class Keeper:
    """Не даёт системе уснуть: Windows — флаги потока, macOS — caffeinate, Linux — systemd-inhibit."""

    def __init__(self):
        self.proc, self.on = None, False

    def hold(self, screen):
        self.release()
        try:
            if sys.platform == "win32":
                import ctypes
                flags = 0x80000000 | 0x00000001 | (0x00000002 if screen else 0)  # CONTINUOUS | SYSTEM | DISPLAY
                self.on = bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))
                return self.on
            if sys.platform == "darwin":
                # -w: caffeinate уйдёт сам, если программа закроется
                command = ["caffeinate", "-i", "-w", str(os.getpid())] + (["-d"] if screen else [])
            else:
                what = "idle:sleep" if screen else "sleep"
                command = ["systemd-inhibit", f"--what={what}", "--who=LOVI Studio",
                           "--why=Не спать", "sleep", "infinity"]
            self.proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.on = True
        except Exception:
            self.proc, self.on = None, False
        return self.on

    def release(self):
        if sys.platform == "win32" and self.on:
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            except Exception:
                journal.note()
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                journal.note()
        self.proc, self.on = None, False


class Timer(QObject):
    changed = Signal()
    warned = Signal()          # осталась минута
    fired = Signal(str)        # действие ушло в систему
    failed = Signal(str)       # система не дала

    def __init__(self):
        super().__init__()
        self.act, self.when, self.minutes = "off", "in", 45
        self.at = self.default_at()        # время «ко времени», секунды эпохи
        self.job = None                    # работа, после которой отбой
        self.running, self.deadline, self.total = False, 0.0, 1.0
        self.waiting = False               # «после задачи»: работа ещё идёт
        self.warning = False
        self.awake, self.awake_minutes, self.awake_until, self.awake_total = False, 60, 0.0, 1.0
        self.screen = True
        self.problem = ""
        self.window = None
        self.keeper = Keeper()
        self.clock = QTimer(self)
        self.clock.setInterval(250)
        self.clock.timeout.connect(self.step)
        self.clock.start()

    @staticmethod
    def default_at():
        t = time.time() + 80 * 60
        return t - t % (15 * 60) + 15 * 60

    # --- что сейчас работает в LOVI -----------------------------------------
    def jobs(self):
        """Работы окна: (сама работа, название, доля 0..1 или None)."""
        window = self.window
        if window is None or getattr(window, "after", None) is None:
            return []
        found = []
        for job in window.after.jobs():
            name, share = "Работа", None
            if job is getattr(window, "converter", None):
                name = "Конвертер"
            elif job is getattr(window, "compressor", None):
                name = "Компрессор"
            elif job is getattr(window, "torrents", None):
                name = "Торрент"
            elif hasattr(job, "work"):   # инструмент
                name, share = getattr(job, "title", "Инструмент"), job.work.share
            else:                        # загрузка
                name = "Загрузчик · " + str(getattr(job, "title", ""))[:40]
                value = getattr(job, "progress", None)
                if isinstance(value, (int, float)):
                    share = value / 100 if value > 1 else value
            found.append((job, name, share))
        return found

    def job_alive(self):
        return any(job is self.job for job, _, _ in self.jobs())

    # --- отбой ----------------------------------------------------------------
    def target(self):
        """Секунд до отбоя, если запустить сейчас."""
        if self.when == "at":
            return max(60.0, self.at - time.time())
        if self.when == "after":
            return GRACE
        return self.minutes * 60.0

    def left(self):
        if not self.running:
            return self.target()
        if self.waiting:
            return GRACE
        return max(0.0, self.deadline - time.monotonic())

    def set_act(self, act):
        if act in ACTS:
            self.act = act
            self.changed.emit()

    def set_when(self, when):
        if self.running:
            self.cancel()
        self.when, self.problem = when, ""
        if when == "at" and self.at < time.time() + 60:
            self.at = self.default_at()
        if when == "after" and not self.job_alive():
            jobs = self.jobs()
            self.job = jobs[0][0] if jobs else None
        self.changed.emit()

    def set_minutes(self, minutes):
        if self.running:
            return
        self.when, self.problem = "in", ""
        seconds = max(1, min(LIMIT * 60, int(round(minutes * 60))))
        self.minutes = seconds // 60 if seconds % 60 == 0 else seconds / 60   # дробные — это секунды
        self.changed.emit()

    def shift_at(self, minutes):
        if self.running:
            return
        self.at += minutes * 60
        while self.at < time.time() + 60:
            self.at += 15 * 60
        self.changed.emit()

    def set_at(self, stamp):
        if self.running:
            return
        self.when, self.at = "at", stamp
        while self.at < time.time() + 60:
            self.at += 24 * 3600
        self.changed.emit()

    def pick_job(self, job):
        if self.running:
            return
        self.when, self.job = "after", job
        self.changed.emit()

    def start(self, act=None, when=None):
        if act:
            self.act = act
        if when:
            self.when = when
        if self.when == "after" and not self.job_alive():
            jobs = self.jobs()
            if not jobs:
                self.problem = "Сейчас в LOVI ничего не работает"
                self.changed.emit()
                return False
            self.job = jobs[0][0]
        self.problem = ""
        self.running, self.warning = True, False
        self.waiting = self.when == "after"
        self.total = self.target()
        self.deadline = time.monotonic() + self.total
        self.changed.emit()
        return True

    def cancel(self):
        self.running = self.waiting = self.warning = False
        self.changed.emit()

    def add(self, minutes=10):
        if self.running and not self.waiting:
            self.deadline += minutes * 60
            self.total += minutes * 60
            self.warning = False
        elif not self.running:
            self.set_minutes(self.minutes + minutes)
        self.changed.emit()

    # --- «Не спать» -----------------------------------------------------------
    def set_awake(self, on, minutes=None):
        if minutes is not None:
            self.awake_minutes = minutes
        if on:
            self.awake = self.keeper.hold(self.screen)
            self.awake_total = self.awake_minutes * 60.0 or 1.0
            self.awake_until = time.monotonic() + self.awake_total
            if not self.awake:
                self.problem = "Система не дала держать компьютер бодрым"
        else:
            self.keeper.release()
            self.awake = False
        self.changed.emit()

    def set_screen(self, on):
        self.screen = on
        if self.awake:
            self.keeper.hold(on)
        self.changed.emit()

    def awake_left(self):
        if not self.awake:
            return self.awake_minutes * 60.0
        if not self.awake_minutes:
            return 0.0
        return max(0.0, self.awake_until - time.monotonic())

    # --- ход ------------------------------------------------------------------
    def step(self):
        if self.awake and self.awake_minutes and self.awake_left() <= 0:
            self.set_awake(False)
        if not self.running:
            return
        if self.waiting:
            if self.job_alive():
                return
            self.waiting = False   # работа кончилась: минута на передумать
            self.total = GRACE
            self.deadline = time.monotonic() + GRACE
        left = self.left()
        if left <= WARN and not self.warning:
            self.warning = True
            self.warned.emit()
        if left <= 0:
            act = self.act
            self.running = self.warning = False
            self.set_awake(False)
            self.changed.emit()
            self.fired.emit(act)
            if not perform(act):
                self.problem = "Система не дала это сделать"
                self.failed.emit(act)
                self.changed.emit()

    def shutdown(self):
        """Программа закрывается: «Не спать» отпускаем, отбой отменяем."""
        self.keeper.release()


_shared = None
KEYS = ("act", "minutes", "awake_minutes", "screen")


def shared(window=None):
    global _shared
    if _shared is None:
        _shared = Timer()
    if window is not None and _shared.window is not window:
        _shared.window = window
        _shared.warned.connect(lambda: show(window))
        restore(_shared, getattr(window, "settings", None) or {})
    return _shared


def show(window):
    """Осталась минута: поднять окно и открыть таймер, чтобы успели отменить."""
    try:
        window.wake()
        window.open_target("timer")
    except Exception:
        journal.note()


def restore(timer, settings):
    saved = settings.get("timer") or {}
    for key in KEYS:
        kind = (int, float) if key == "minutes" else type(getattr(timer, key))
        if key in saved and isinstance(saved[key], kind):
            setattr(timer, key, saved[key])
    if timer.act not in ACTS:
        timer.act = "off"
    timer.minutes = max(1 / 60, min(LIMIT, timer.minutes))
    if timer.awake_minutes not in DURATIONS:
        timer.awake_minutes = 60


def remember(settings):
    timer = shared()
    settings["timer"] = {key: getattr(timer, key) for key in KEYS}
    try:
        from .. import store
        store.save_settings(settings)
    except OSError:
        pass
