"""Два шага после поворота головы: моргнуть (обоими глазами или одним) и открыть рот. Без Qt и камеры."""
import numpy as np

from ..lock.liveness import LEFT_EYE, RIGHT_EYE

MOUTH = (13, 14, 78, 308)          # верхняя губа, нижняя губа и уголки рта в сетке лица
SHUT, OPENED = .55, .8             # доля от обычного раскрытия глаза
GAPE, CALM = .38, .18              # раскрытие рта к его ширине


def _ratio(points, a, b, top, low):
    return float(np.linalg.norm(points[top] - points[low]) / max(np.linalg.norm(points[a] - points[b]), 1e-6))


def eyes(points):
    return _ratio(points, *RIGHT_EYE), _ratio(points, *LEFT_EYE)


def mouth(points):
    top, low, a, b = MOUTH
    return _ratio(points, a, b, top, low)


class Steps:
    def __init__(self):
        self.stage = "blink"            # blink → mouth → done
        self.usual = [0.0, 0.0]         # обычное раскрытие каждого глаза
        self.seen = 0
        self.shut = False
        self.calm = False

    def update(self, points):
        """points — сетка (468, 2) в пикселях кадра или None."""
        if points is None:
            return self.stage
        if self.stage == "blink":
            now = eyes(points)
            if self.seen < 6:
                self.seen += 1
                self.usual = [max(u, n) for u, n in zip(self.usual, now)]
                return self.stage
            ratios = [n / max(u, .1) for n, u in zip(now, self.usual)]
            if min(ratios) <= SHUT:
                self.shut = True
            elif self.shut and min(ratios) >= OPENED:
                self.stage = "mouth"
            else:
                self.usual = [max(u * .98, n) for u, n in zip(self.usual, now)]
        elif self.stage == "mouth":
            gap = mouth(points)
            if gap <= CALM:
                self.calm = True
            elif self.calm and gap >= GAPE:
                self.stage = "done"
        return self.stage
