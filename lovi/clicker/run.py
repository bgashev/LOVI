"""Исполнение: шаги по порядку, столько раз, сколько просили. Остановить можно в любой миг."""
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import eye, steps as made
from .hands import Hands

PATIENCE = 30.0      # с: столько ждём картинку, прежде чем признаться, что её нет
LOOK = .22           # с между взглядами на экран
CALM = 1.4           # с: дольше этого не ждём, пока докатится прокрутка
GRACE = 1.2          # с: сразу не сдаёмся, даже если просили не ждать
SOFTEN = 2.5         # с безуспешных поисков, после которых верим и чуть менее похожему, но только на прежнем месте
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
        self.slip = 0.0, 0.0                   # на сколько окно съехало с места, где его записали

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
        self.slip = 0.0, 0.0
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
            if step["at"]:                     # крутим там же, где крутил человек, а не где мышь осталась
                hands.go(step["at"][0] + self.slip[0], step["at"][1] + self.slip[1], stop=self.cut)
            hands.wheel(step["lines"])
            return self.calm()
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

    def calm(self):
        """Прокрутка плавная: следующий шаг ждёт, пока страница остановится."""
        end, seen = time.monotonic() + CALM, None
        while time.monotonic() < end:
            self.rest(.09)
            try:
                seen, quiet = eye.still(seen)
            except OSError:
                return
            if quiet:
                return

    def spot(self, want, step, like):
        """Место картинки, если оно стоит на месте: окно может ещё выезжать, тогда нажатие ушло бы мимо."""
        k = eye.density()
        near = step["at"][0] + self.slip[0] - step["spot"][0] / k, step["at"][1] + self.slip[1] - step["spot"][1] / k
        try:
            seen = eye.find(want, like / 100, near=near)
            if seen is None:
                return None
            self.rest(.07)
            x, y = round(seen[0]), round(seen[1])
            box = [round(v) for v in (x - 14, y - 14, x + want.width / k + 14, y + want.height / k + 14)]
            again = eye.find(want, like / 100, box if k == 1 else None, near=seen)
        except OSError:                        # экран заблокирован или система спрашивает разрешение: подождём
            return None
        return again if again and max(abs(again[0] - seen[0]), abs(again[1] - seen[1])) <= 2 else None

    def place(self, n, step):
        """Куда нажимать: (x, y); None — шаг пропускаем."""
        if step["how"] == "xy":
            return tuple(step["at"])
        want = made.unpack(step["pic"])
        if want is None:
            raise Stop(f"Шаг {n + 1}: место не выбрано")
        end, told = time.monotonic() + PATIENCE, False
        while True:
            seen = self.spot(want, step, step["like"])
            if not seen and step["miss"] == "wait" and time.monotonic() > end - PATIENCE + SOFTEN:
                seen = self.spot(want, step, step["like"] - 8)        # кнопка подсветилась или чуть поменяла оттенок
                if seen and max(abs(seen[k] + step["spot"][k] / eye.density() - step["at"][k] - self.slip[k]) for k in (0, 1)) > 40:
                    seen = None
            if seen:
                if told:
                    self.waiting.emit(False)
                k = eye.density()
                self.found.emit((seen[0], seen[1], want.width / k, want.height / k))
                x, y = seen[0] + step["spot"][0] / k, seen[1] + step["spot"][1] / k
                self.slip = x - step["at"][0], y - step["at"][1]
                return x, y
            early = time.monotonic() < end - PATIENCE + GRACE            # «пропустить» и «стоп» тоже дают окну открыться
            if step["miss"] == "skip" and not early and step["kind"] != "see":
                return None
            if step["miss"] == "stop" and not early and step["kind"] != "see":
                raise Stop(f"Шаг {n + 1}: не нашёл «{step['name'] or 'картинку'}»")
            if time.monotonic() > end:
                raise Stop(f"Шаг {n + 1}: ждал {PATIENCE:.0f} с, «{step['name'] or 'картинка'}» не появилась")
            if not told:
                told = True
                self.waiting.emit(True)
            self.rest(LOOK)
