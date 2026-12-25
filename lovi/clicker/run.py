"""Исполнение: шаги по порядку, столько раз, сколько просили. Остановить можно в любой миг."""
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import eye, steps as made
from .hands import Hands

PATIENCE = 30.0      # с: столько ждём картинку, прежде чем признаться, что её нет
LOOK = .22           # с между взглядами на экран
AFTER = .22          # с после каждого действия: окну надо успеть ответить


class Stop(Exception):
    """Остановили: причина словами."""


class Runner(QObject):
    stepped = Signal(int, object, int)     # номер шага, номер внутри записи, круг
    found = Signal(object)                 # (x, y, w, h) — где нашли, для подсветки
    waiting = Signal(bool)                 # ищем картинку, её пока нет
    ended = Signal(str, bool)              # чем кончилось, всё ли хорошо

    def __init__(self, parent=None, hands=None):
        super().__init__(parent)
        self.hands = hands or Hands()
        self.flag, self.thread, self.why = threading.Event(), None, ""

    @property
    def on(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, steps, times=1):
        """times = 0 — пока не остановят."""
        if self.on:
            return False
        self.flag.clear()
        self.why = ""
        self.thread = threading.Thread(target=self.work, args=(steps, times), daemon=True)
        self.thread.start()
        return True

    def stop(self, why="Остановлено"):
        self.why = self.why or why
        self.flag.set()

    def cut(self):
        """Пора ли остановиться; заодно слушаем Esc и угол экрана."""
        if not self.flag.is_set():
            why = self.hands.halted()
            if why:
                self.stop("Остановлено: Esc" if why == "Esc" else "Остановлено: мышь в углу")
        return self.flag.is_set()

    def rest(self, seconds):
        end = time.monotonic() + seconds
        while True:
            if self.cut():
                raise Stop(self.why)
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(.05, left))

    def work(self, steps, times):
        line, good = "", True
        try:
            round_, order = 0, made.flat(steps)
            while times == 0 or round_ < times:
                round_ += 1
                for n, inside, step in order:
                    if self.cut():
                        raise Stop(self.why)
                    self.stepped.emit(n, inside, round_)
                    self.do(n, step)
                    if step["kind"] != "wait":
                        self.rest(AFTER)
            line = "Готово" if times == 1 else f"Готово: {made.many(times, 'раз', 'раза', 'раз')}"
        except Stop as end:
            line, good = str(end) or "Остановлено", False
        except Exception as problem:
            line, good = f"Не получилось: {problem}", False
        self.ended.emit(line, good)

    def do(self, n, step):
        kind, hands = step["kind"], self.hands
        if kind == "wait":
            return self.rest(float(step["seconds"]))
        if kind == "wheel":
            return hands.wheel(step["lines"])
        if kind == "text":
            return hands.text(step["value"], self.cut)
        if kind == "keys":
            for combo in [c for c in step["value"].splitlines() if c.strip()]:
                hands.keys(combo)
                self.rest(.08)
            return
        at = self.place(n, step)
        if at is None:
            return
        x, y = at
        if kind == "drag":
            dx, dy = step["to"][0] - step["at"][0], step["to"][1] - step["at"][1]
            hands.drag(x, y, x + dx, y + dy, self.cut)
        elif kind != "see":
            hands.click(x, y, "right" if kind == "right" else "left", 2 if kind == "double" else 1, self.cut)

    def place(self, n, step):
        """Куда нажимать: (x, y); None — шаг пропускаем."""
        if step["how"] == "xy":
            return tuple(step["at"])
        want = made.unpack(step["pic"])
        if want is None:
            raise Stop(f"Шаг {n + 1}: место не выбрано")
        end, told = time.monotonic() + PATIENCE, False
        while True:
            seen = eye.find(want, step["like"] / 100)
            if seen:
                if told:
                    self.waiting.emit(False)
                k = eye.density()
                self.found.emit((seen[0], seen[1], want.width / k, want.height / k))
                return seen[0] + step["spot"][0] / k, seen[1] + step["spot"][1] / k
            if step["miss"] == "skip" and step["kind"] != "see":
                return None
            if step["miss"] == "stop" and step["kind"] != "see":
                raise Stop(f"Шаг {n + 1}: не нашёл «{step['name'] or 'картинку'}»")
            if time.monotonic() > end:
                raise Stop(f"Шаг {n + 1}: ждал {PATIENCE:.0f} с, «{step['name'] or 'картинка'}» не появилась")
            if not told:
                told = True
                self.waiting.emit(True)
            self.rest(LOOK)
