"""Замер задержки «камера → курсор». Камеру и экран меряем вспышкой: белим экран и ждём, когда это увидит
камера. Распознавание и ожидание кадра считаются на ходу, курсор — расчётом по той же пружине, что его ведёт."""
import math
import statistics
from collections import deque

from .mover import Glide

ROUNDS, DARK, GIVE_UP = 6, .9, 1.2      # вспышек, секунд темноты перед каждой и сколько ждём отклик
LEAST_RISE = 2.5                        # на столько должно посветлеть в кадре (0…255)


class Probe:
    """Вспышки по кругу. tick() говорит, какой сейчас экран, seen() получает яркость кадра камеры."""

    def __init__(self, now):
        self.round, self.white, self.since = 0, False, now
        self.base, self.delays = [], []

    @property
    def done(self):
        return self.round >= ROUNDS

    def tick(self, now):
        """True: экран сейчас белый."""
        if not self.done:
            if not self.white and now - self.since >= DARK and len(self.base) >= 3:
                self.white, self.since = True, now
            elif self.white and now - self.since >= GIVE_UP or not self.white and now - self.since >= DARK * 3:
                self._next(now)
        return self.white

    def seen(self, now, bright):
        if self.done:
            return
        if not self.white:
            if now - self.since > DARK / 2:              # хвост прошлой вспышки уже погас
                self.base = [*self.base, bright][-20:]
            return
        level = statistics.median(self.base)
        noise = statistics.median(abs(v - level) for v in self.base)
        if bright > level + max(LEAST_RISE, 6 * noise):
            self.delays.append(now - self.since)
            self._next(now)

    def _next(self, now):
        self.round, self.white, self.since, self.base = self.round + 1, False, now, []

    def result(self):
        """Секунды или None: вспышку камера почти не заметила."""
        return statistics.median(self.delays) if len(self.delays) >= 3 else None


class _Still:
    """Мышь понарошку: расчёту пружины настоящая не нужна."""
    at = (0, 0)

    def where(self):
        return self.at

    def to(self, x, y):
        self.at = (x, y)

    def screen(self):
        return (0, 0, 100000, 1000)

    def do(self, action):
        pass


def cursor_lag(stiff, fps):
    """На сколько секунд курсор отстаёт от руки, ведущей ровно: расчёт той же пружиной."""
    glide = Glide(_Still(), stiff)
    fps, speed = max(5.0, min(60.0, fps or 30.0)), 900.0
    t, due, behind = 0.0, 0.0, []
    while t < 2.0:
        if t >= due:
            glide.push(("to", speed * t, 500))
            glide.frame(t + 1.0)
            due += 1 / fps
        glide.tick(t + 1.0, 1 / 120)
        t += 1 / 120
        if t > 1.0:
            behind.append((speed * t - glide.x) / speed)
    return max(0.0, statistics.fmean(behind))


class Stages:
    """Сколько кадр ждёт очереди и сколько его разбирают: последние полторы сотни кадров."""

    def __init__(self):
        self.wait, self.think = deque(maxlen=150), deque(maxlen=150)

    def add(self, wait, think):
        self.wait.append(wait)
        self.think.append(think)

    def median(self):
        if not self.think:
            return None, None
        return statistics.median(self.wait), statistics.median(self.think)


def report(flash, wait, think, lag, camera, done, on_gpu):
    """Строки для окна: [(что, сколько)], и слово о самом медленном месте."""
    ms = lambda v: "не вышло" if v is None else f"{v * 1000:.0f} мс"
    rows = [("Камера и экран", ms(flash)), ("Ожидание кадра", ms(wait)), ("Распознавание", ms(think)), ("Плавность курсора", "≈ " + ms(lag))]
    parts = {"Камера и экран": flash or 0, "Ожидание кадра": wait or 0, "Распознавание": think or 0, "Плавность курсора": lag or 0}
    total = sum(parts.values())
    rows.append(("Всего", ("≈ " if flash is not None else "больше ") + ms(total)))
    rows.append(("Камера даёт", f"{camera:.0f} кадров/с, разобрано {done:.0f}"))
    rows.append(("Считает", "видеокарта" if on_gpu else "процессор"))
    worst = max(parts, key=parts.get)
    advice = {"Камера и экран": "Тормозит сама камера: добавь света или возьми камеру побыстрее",
              "Ожидание кадра": "Кадры ждут очереди: закрой тяжёлые программы",
              "Распознавание": "Тормозит распознавание: попробуй видеокарту",
              "Плавность курсора": "Больше всего даёт плавность: убавь «Плавность» у курсора"}[worst]
    if flash is None:
        advice = "Вспышку камера не заметила: притуши свет в комнате и сядь ближе к экрану"
    return rows, advice
