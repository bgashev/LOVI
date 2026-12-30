"""Плавный курсор. Камера даёт цель 15–60 раз в секунду, а курсор идёт к ней 120 раз в секунду:
пружиной без перелёта и с небольшим упреждением по скорости руки, поэтому ступенек кадров не видно.

Glide считает (проверяется без потоков), Mover крутит его в своём потоке и один трогает мышь."""
import math
import sys
import threading
import time

from .magnet import pull

RATE = 120              # шагов курсора в секунду
LEAD = .7               # насколько забегать вперёд по скорости руки между кадрами
STEP = 1 / 240          # шаг расчёта пружины
TAKEN = 8               # на столько точек человек сам сдвинул мышь: уступаем


class Glide:
    def __init__(self, system, stiff=42.0):
        self.system, self.stiff = system, stiff
        self.taken = False
        self.magnet = None          # у кого спросить кнопку рядом (только Windows)
        self.stop()

    def stop(self):
        """Встать там, где курсор сейчас."""
        x, y = self.system.where()
        self.x, self.y, self.vx, self.vy = float(x), float(y), 0.0, 0.0
        self.tx, self.ty = self.x, self.y        # цель
        self.px, self.py = self.x, self.y        # цель прошлого кадра
        self.speed = (0.0, 0.0)
        self.framed, self.every = 0.0, 1 / 30
        self.bank = [0.0, 0.0]                   # прокрутка, ещё не отданная системе
        self.queue = []
        self.drift = 0.0
        self.written = self.expected = (x, y)
        self.ox, self.oy = 0.0, 0.0              # насколько курсор сейчас притянут к кнопке
        self.held, self.moved = False, -1e9      # зажата ли кнопка и когда курсор вела рука

    def _inside(self, x, y):
        left, top, width, height = self.system.screen()
        return min(max(x, left), left + width - 1), min(max(y, top), top + height - 1)

    # --- что решил кадр ---
    def push(self, action):
        kind = action[0]
        if kind in ("to", "by"):
            self.moved = self.framed
        if kind == "to":
            self.tx, self.ty = self._inside(action[1], action[2])
        elif kind == "by":
            self.tx, self.ty = self._inside(self.tx + action[1], self.ty + action[2])
        elif kind == "scroll":
            self.bank[0] += action[1]
            self.bank[1] += action[2]
        else:
            self.queue.append(action)

    def frame(self, now):
        """Кадр разобран: запоминаем скорость цели."""
        gap = now - self.framed
        if self.framed and .005 < gap < .25:
            self.every += .3 * (gap - self.every)
            self.speed = ((self.tx - self.px) / gap, (self.ty - self.py) / gap)
        else:
            self.speed = (0.0, 0.0)
        self.framed, self.px, self.py = now, self.tx, self.ty

    # --- шаг курсора ---
    def tick(self, now, dt):
        dt = min(max(dt, 1e-4), .05)
        self._yield(dt)
        for action in self.queue:
            # нажимаем там, где курсор виден, а не там, куда он ещё едет
            self.tx, self.ty = self.px, self.py = self.x, self.y
            self.vx = self.vy = 0.0
            self.speed = (0.0, 0.0)
            if action[0] in ("down", "up"):
                self.held = action[0] == "down"
            self.system.do(action)
        self.queue.clear()
        self._scroll(dt)
        ahead = min(max(now - self.framed, 0.0), self.every) * LEAD
        gx, gy = self._inside(self.tx + self.speed[0] * ahead, self.ty + self.speed[1] * ahead)
        if abs(gx - self.x) < .3 and abs(gy - self.y) < .3 and abs(self.vx) < 4 and abs(self.vy) < 4:
            self.x, self.y, self.vx, self.vy = gx, gy, 0.0, 0.0
        else:
            w, left = self.stiff, dt
            while left > 1e-6:
                h = min(STEP, left)
                left -= h
                self.vx += (w * w * (gx - self.x) - 2 * w * self.vx) * h
                self.vy += (w * w * (gy - self.y) - 2 * w * self.vy) * h
                self.x += self.vx * h
                self.y += self.vy * h
        self._attract(now, dt)
        ox, oy = self.ox, self.oy
        at = tuple(map(round, self._inside(self.x + ox, self.y + oy))) if ox or oy else (round(self.x), round(self.y))
        if at != self.written:
            self.system.to(*at)
            self.written, self.expected = at, self.system.where()     # система могла прижать к краю монитора
            if abs(self.expected[0] - at[0]) + abs(self.expected[1] - at[1]) > 2:
                self.x, self.y = self.expected[0] - ox, self.expected[1] - oy
                self.written = self.expected

    def _attract(self, now, dt):
        """Магнит сдвигает только то, что видно: цель руки остаётся своей, поэтому кнопка не «липнет».
        Пока зажата кнопка мыши или рукой никто не ведёт, сдвиг не меняется."""
        if self.magnet is None or self.held or now - self.moved > .3:
            return
        wx, wy = pull(self.x, self.y, self.magnet.rect, math.hypot(self.vx, self.vy), (self.vx, self.vy))
        share = 1 - math.exp(-dt * 12)
        self.ox += (wx - self.ox) * share
        self.oy += (wy - self.oy) * share
        if abs(self.ox) < .2 and abs(self.oy) < .2 and not wx and not wy:
            self.ox, self.oy = 0.0, 0.0

    def _yield(self, dt):
        x, y = self.system.where()
        dx, dy = x - self.expected[0], y - self.expected[1]
        self.drift *= math.exp(-dt * 8)
        if dx or dy:                       # мышь подвинули не мы: не тянем обратно
            self.drift += abs(dx) + abs(dy)
            self.x += dx
            self.y += dy
            self.tx, self.ty, self.px, self.py = self.x, self.y, self.x, self.y
            self.vx = self.vy = 0.0
            self.speed = (0.0, 0.0)
            self.written = self.expected = (x, y)
            if self.ox or self.oy:         # человек взял мышь: магнит отпускает сразу
                self.x, self.y = self.tx, self.ty = self.px, self.py = float(x), float(y)
                self.ox, self.oy = 0.0, 0.0
            self.moved = -1e9
            if self.drift > TAKEN:
                self.taken, self.drift = True, 0.0

    def _scroll(self, dt):
        share = 1 - math.exp(-dt * 20)
        out = [0.0, 0.0]
        for i in (0, 1):
            out[i] = self.bank[i] * share if abs(self.bank[i]) > 1 else self.bank[i]
            self.bank[i] -= out[i]
        if out[0] or out[1]:
            self.system.do(("scroll", out[0], out[1]))


class Mover(threading.Thread):
    def __init__(self, system, stiff=42.0):
        super().__init__(daemon=True, name="visor-cursor")
        self.glide = Glide(system, stiff)
        self.lock = threading.Lock()
        self.over = threading.Event()
        self.ticks = 0

    def apply(self, actions, now):
        with self.lock:
            for action in actions:
                self.glide.push(action)
            self.glide.frame(now)

    def halt(self, actions=()):
        """Человек взял мышь: встать, отпустить зажатое."""
        with self.lock:
            self.glide.stop()
            for action in actions:
                self.glide.system.do(action)

    def target(self):
        return self.glide.tx, self.glide.ty

    def take(self):
        """True один раз, если человек сам двинул мышь."""
        with self.lock:
            was, self.glide.taken = self.glide.taken, False
        return was

    def run(self):
        winmm = None
        if sys.platform == "win32":            # иначе Windows будит поток раз в 15 мс
            import ctypes
            winmm = ctypes.windll.winmm
            winmm.timeBeginPeriod(1)
        try:
            last = due = time.perf_counter()
            while not self.over.is_set():
                due = max(due + 1 / RATE, time.perf_counter())
                time.sleep(max(due - time.perf_counter(), 0))
                now = time.perf_counter()
                with self.lock:
                    if not self.over.is_set():
                        self.glide.tick(time.monotonic(), now - last)
                last = now
                self.ticks += 1
        finally:
            if winmm:
                winmm.timeEndPeriod(1)

    def stop(self):
        self.over.set()
        if self.is_alive():
            self.join(1.0)
