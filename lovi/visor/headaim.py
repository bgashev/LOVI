"""Наведение головой: повернул голову — курсор прыгнул в ту часть экрана, дальше доводишь рукой.
Без Qt: проверяется на числах."""
import math

WIDE, HIGH = .32, .22      # поворот и наклон головы (радианы), при которых курсор у края экрана
JUMP = .12                 # прыгаем, только если голова повернулась дальше этого (радианы)
SETTLE, STILL = .18, .03   # голова должна замереть: иначе курсор скачет посреди поворота


class HeadAim:
    def __init__(self):
        self.reset()

    def reset(self):
        self.soft = self.anchor = self.rest = None           # в радианах: как повёрнута голова, без поправки на камеру
        self.since = self.last = 0.0

    def update(self, pose, level, screen, now):
        """pose: (поворот, наклон) головы, level: как она стоит обычно. Возвращает ("snap", x, y) или None.
        Прыжок только когда повернулась сама голова: привыкание level курсор не двигает."""
        left, top, width, height = screen
        gap, self.last = now - self.last, now
        if gap > .5:
            self.reset()
            self.last = now
        if self.soft is None:
            self.soft = self.anchor = self.rest = tuple(pose)
            self.since = now
            return None
        share = min(1.0, max(gap, 0.0) * 12)
        self.soft = tuple(s + (a - s) * share for s, a in zip(self.soft, pose))
        if math.dist(self.soft, self.rest) > STILL:
            self.rest, self.since = self.soft, now
            return None
        if now - self.since < SETTLE or math.dist(self.soft, self.anchor) < JUMP:
            return None
        self.anchor = self.soft
        x = left + width * (.5 + max(-1.0, min(1.0, (self.soft[0] - level[0]) / WIDE)) / 2)
        y = top + height * (.5 + max(-1.0, min(1.0, (self.soft[1] - level[1]) / HIGH)) / 2)
        return ("snap", min(left + width - 1, x), min(top + height - 1, y))
