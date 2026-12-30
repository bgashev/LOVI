"""«Запомнить меня» поворотом головы: сначала лицо прямо, потом по кругу. Снимки с поворотом не для вида:
из них получаются отдельные образцы (слева, справа, сверху, снизу), по которым тебя узнают и когда ты
сидишь боком. Без Qt и камеры: на вход лица и время, на выход что показать."""
import math

from . import owner, watch

TICKS = 48                     # делений в кольце
FRONT = 5                      # снимков прямо
EACH = 3                       # снимков на каждую сторону, больше не нужно
WIDE = 70                      # лицо уже этого слишком далеко
TURN_X, TURN_Y = .16, .10      # поворот и наклон, с которых голова «повёрнута»
REACH = 3                      # сколько делений в обе стороны зажигает одно положение головы
ENOUGH = .8                    # столько кольца достаточно, остальное дорисуется само
ALIKE = .30                    # снимок с поворотом обязан быть похож на лицо прямо: чужое лицо не подмешать
STALL, LIMIT = 20.0, 75.0      # без движения вперёд и всего на запись


class Enrollment:
    def __init__(self, now):
        self.born = self.moved = now
        self.front, self.base, self.mean = [], [], None
        self.sides = {side: [] for side in "lrud"}
        self.lit = [False] * TICKS
        self.sampled = 0.0

    def count(self):
        """Готовность в процентах."""
        if self.mean is None:
            return int(15 * len(self.front) / FRONT)
        return 15 + int(85 * min(sum(self.lit) / (TICKS * ENOUGH), 1.0))

    def update(self, faces, now, numbers):
        """faces — лица кадра, крупные первыми; numbers(пять точек) → 128 чисел. Возвращает состояние."""
        out = {"stage": "front" if self.mean is None else "turn", "hint": "", "look": None, "box": None}
        if now - self.moved > STALL or now - self.born > LIMIT:
            out["stage"] = "failed"
        elif not faces:
            out["hint"] = "lost"
        else:
            out["box"] = faces[0]["box"]
            if faces[0]["box"][2] < WIDE:
                out["hint"] = "far"
            elif self.mean is None:
                self._front(faces[0], now, numbers, out)
            else:
                self._turn(faces[0], now, numbers, out)
        out.update(lit=tuple(self.lit), share=self.count(), front=len(self.front) / FRONT)
        return out

    def _front(self, main, now, numbers, out):
        yaw, pitch = watch.turn(main["marks"])
        if abs(yaw) >= .2:
            out["hint"] = "straight"
            return
        if now - self.sampled < .25:
            return
        self.front.append(numbers(main["marks"]))
        self.base.append((yaw, pitch))
        self.sampled = self.moved = now
        if len(self.front) >= FRONT:
            self.mean = owner.average(self.front)
            self.base = [sum(v) / len(v) for v in zip(*self.base)]
            out["stage"] = "turn"

    def _turn(self, main, now, numbers, out):
        yaw, pitch = watch.turn(main["marks"])
        x, y = (yaw - self.base[0]) / TURN_X, (pitch - self.base[1]) / TURN_Y
        far = math.hypot(x, y)
        if far > .35:
            out["look"] = (math.atan2(y, x), min(far, 1.0))       # 0 — вправо на экране, дальше по часовой
        if far >= 1:
            at = round(math.atan2(y, x) / (2 * math.pi) * TICKS)
            for i in range(at - REACH, at + REACH + 1):
                if not self.lit[i % TICKS]:
                    self.lit[i % TICKS], self.moved = True, now
            side = ("r" if x > 0 else "l") if abs(x) >= abs(y) else ("d" if y > 0 else "u")
            if len(self.sides[side]) < EACH and now - self.sampled >= .2 and abs(yaw - self.base[0]) < .5:
                vector = numbers(main["marks"])
                if owner.like(vector, self.mean) >= ALIKE:
                    self.sides[side].append(vector)
                    self.sampled = self.moved = now
        if sum(self.lit) >= TICKS * ENOUGH and self.sides["l"] and self.sides["r"]:
            self.lit = [True] * TICKS
            out.update(stage="done", owner=self.mean,
                       views=[owner.average(found) for found in self.sides.values() if found])
