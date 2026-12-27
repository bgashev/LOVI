"""Движение дока без окон: где стоит каждый значок, насколько вырос и куда едет. Проверяется тестами отдельно."""
import math

THIN = 13                    # место под разделитель


def ease(dt, speed):
    return 1 - math.exp(-dt * speed)


def slide(at, speed, goal, dt, pull):
    """Доехать до goal без рывка: (место, скорость). Скорость не обрывается, поэтому на полпути можно развернуться."""
    off = at - goal
    push, fade = speed + pull * off, math.exp(-pull * dt)
    at, speed = goal + (off + push * dt) * fade, (speed - pull * push * dt) * fade
    return (goal, 0.0) if abs(at - goal) < .0015 and abs(speed) < .03 else (at, speed)


class Cell:
    """Один значок в движении."""

    def __init__(self, key, gap=False):
        self.key, self.gap = key, gap
        self.at, self.scale, self.near, self.lift, self.squash = None, 1.0, 0.0, 0.0, 0.0
        self.size, self.born = 0.0, 0.0
        self.start = None                    # с какой секунды прыгает


class Row:
    """keys — порядок значков, «|…» — разделители. length — длина края экрана."""

    def __init__(self):
        self.cells, self.keys = {}, []
        self.size, self.gap, self.shown, self.hot = 52.0, 9.0, 1.0, 0.0
        self.speed = 0.0                             # с какой скоростью док выезжает или прячется
        self.hole, self.hole_size = None, 0.0        # щель под то, что несут
        self.start = self.end = self.whole = 0.0
        self.last = None                             # где мышь была только что: уходя, ряд не прыгает к середине

    def put(self, keys):
        self.keys = list(keys)
        for key in keys:
            if key not in self.cells:
                self.cells[key] = Cell(key, key[0] == "|")
        for key in [k for k in self.cells if k not in keys]:
            del self.cells[key]

    def settle(self, state, length, shown=True):
        """Сразу поставить всё на места, без движения."""
        for _ in range(400):
            self.step(1 / 30, state, length, None, shown)

    def step(self, dt, state, length, mouse, shown):
        """mouse — место вдоль края или None. Отдаёт True, пока что-то ещё движется."""
        keys = self.keys
        icons = sum(not self.cells[k].gap for k in keys)
        gaps = len(keys) - icons
        zoom = state["hover"] == "zoom"
        need = icons * state["size"] + gaps * THIN + max(0, len(keys) - 1) * state["gap"] + (state["size"] + state["gap"] if self.hole is not None else 0)
        fit = min(1.0, (length - (110 if zoom else 60)) / need) if need else 1.0
        before = (self.size, self.gap, self.hole_size, self.start, self.end)
        goal, warm = 1.0 if shown else 0.0, 1.0 if mouse is not None else 0.0
        going = self.shown != goal or self.speed != 0 or self.hot != warm        # до самого конца: иначе последняя четверть пути шла ступеньками
        self.size += (state["size"] * fit - self.size) * ease(dt, 14)
        self.gap += (state["gap"] * fit - self.gap) * ease(dt, 14)
        self.shown, self.speed = slide(self.shown, self.speed, goal, dt, 22 if shown else 16)
        self.shown = max(0.0, min(1.0, self.shown))
        self.hot += (warm - self.hot) * ease(dt, 16 if warm else 9)
        if abs(self.hot - warm) < .002:
            self.hot = warm
        self.hole_size += ((self.size + self.gap if self.hole is not None else 0.0) - self.hole_size) * ease(dt, 18)
        power = state["power"] / 100
        most, reach = 1 + power * 1.15, self.size * 2.9
        # покой: середины без увеличения, по ним считаем, кто под мышью
        rest, x = [], 0.0
        for n, key in enumerate(keys):
            if n == self.hole:
                x += self.hole_size
            wide = THIN if self.cells[key].gap else self.size
            rest.append((x + wide / 2, wide))
            x += wide + self.gap
        whole = x - (self.gap if keys else 0) + (self.hole_size if self.hole is not None and self.hole >= len(keys) else 0)
        first = (length - whole) / 2
        self.whole = whole
        self.last = mouse if mouse is not None else self.last if self.hot > .01 else None
        hold = None if self.last is None else self.last - first
        spots, x, fixed, moving = [], 0.0, None, 0.0
        for n, (key, (middle, wide)) in enumerate(zip(keys, rest)):
            cell = self.cells[key]
            if n == self.hole:
                x += self.hole_size
            far = abs(hold - middle) if hold is not None else 1e9          # мышь ушла: лупа гаснет на том же месте, а не пропадает
            near = (math.cos(far / reach * math.pi) + 1) / 2 if far < reach else 0.0
            goal = 1 + (most - 1) * near * self.hot if zoom and not cell.gap else 1.0
            moving = max(moving, abs(goal - cell.scale), abs(near * self.hot - cell.near))
            cell.scale += (goal - cell.scale) * ease(dt, 26)
            cell.near = near * self.hot
            size = wide * cell.scale
            if hold is not None and fixed is None and middle - wide / 2 - self.gap / 2 <= hold <= middle + wide / 2 + self.gap / 2:
                left = hold - middle + wide / 2                 # внутри значка точка едет вместе с ним, а промежуток не растёт: иначе скачок на каждой границе
                fixed = x + (left if left < 0 else size + left - wide if left > wide else left / wide * size)
            spots.append((x, size))
            x += size + self.gap
        total = x - (self.gap if keys else 0) + (self.hole_size if self.hole is not None and self.hole >= len(keys) else 0)
        shift = (length - total) / 2
        if fixed is not None:                               # точка под мышью стоит на месте, растут соседи
            shift = shift * (1 - self.hot) + (self.last - fixed) * self.hot
        for key, (x, size) in zip(keys, spots):
            cell, goal = self.cells[key], x + shift
            if cell.at is None:
                cell.at = goal
            moving = max(moving, abs(goal - cell.at) / 40)
            cell.at += (goal - cell.at) * ease(dt, 60 if self.hot > .05 else 14)
            cell.size = size
            cell.lift = cell.near * power * 34 if state["hover"] == "lift" else 0.0
            if cell.born < 1:
                cell.born = min(1.0, cell.born + dt * 4)
                moving = 1.0
        self.start = self.cells[keys[0]].at if keys else (length - self.hole_size) / 2
        self.end = self.cells[keys[-1]].at + self.cells[keys[-1]].size if keys else (length + self.hole_size) / 2
        if self.hole is not None:
            self.start, self.end = min(self.start, shift), max(self.end, shift + total)
        after = (self.size, self.gap, self.hole_size, self.start, self.end)
        return going or moving > .002 or any(abs(a - b) > .02 for a, b in zip(before, after))

    def under(self, at):
        """Кто под точкой вдоль края."""
        for key in self.keys:
            cell = self.cells[key]
            if not cell.gap and cell.at is not None and cell.at - self.gap / 2 <= at <= cell.at + cell.size + self.gap / 2:
                return key
        return None

    def slot(self, at, keys=None):
        """Перед каким по счёту встанет то, что отпустят в этой точке."""
        keys = self.keys if keys is None else keys
        return sum(self.cells[k].at is not None and self.cells[k].at + self.cells[k].size / 2 < at for k in keys)

    def islands(self):
        """Куски подложки: между разделителями."""
        out = []
        for key in self.keys:
            cell = self.cells[key]
            if cell.gap:
                out.append(None)
            elif out and out[-1]:
                out[-1][1] = cell.at + cell.size
            else:
                out.append([cell.at, cell.at + cell.size])
        return [q for q in out if q]


def hop(t):
    """Прыжок при запуске: (подъём в долях размера, приплюснутость)."""
    q = t * 2.5
    n = min(2, int(q))
    u = q - n
    return abs(math.sin(u * math.pi)) * (.9, .5, .16)[n], .08 if u < .12 or u > .88 else 0.0


def drop(t):
    a = math.sin(t * math.pi * 3.2) * (1 - t) ** 1.4 * .34
    return max(0.0, -a) * .6, a


def squish(t):
    return 0.0, math.sin(t * math.pi * 3) * (1 - t) * .16
