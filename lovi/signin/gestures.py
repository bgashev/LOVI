"""Два шага после поворота головы: моргнуть (обоими глазами или одним) и открыть рот. Без Qt и камеры."""
from collections import deque

import numpy as np

from ..lock.liveness import LEFT_EYE, RIGHT_EYE, SURE_OPEN, closed_by_net, reopened

MOUTH = (13, 14, 78, 308)          # верхняя губа, нижняя губа и уголки рта в сетке лица
SHUT, WINK = .76, .65              # доля от обычного раскрытия: моргнул обоими / подмигнул одним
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
        self.recent = deque(maxlen=45)  # последние кадры: по ним считаем обычное раскрытие
        self.shut, self.low = None, 1.0 # какие глаза закрыты и насколько сильно
        self.by_net = False
        self.calm = False

    def update(self, points, net=None):
        """points — сетка (468, 2) в пикселях кадра или None; net — открыты ли глаза по картинке."""
        if points is None:
            return self.stage
        if self.stage == "blink":
            now = eyes(points)
            self.recent.append(now)
            if len(self.recent) < 6:
                return self.stage
            # не максимум: один раз вытаращенные глаза не должны задирать планку
            usual = np.percentile(self.recent, 70, axis=0)
            ratios = [n / max(float(u), .1) for n, u in zip(now, usual)]
            mean = sum(ratios) / 2
            if self.shut is None:
                found = closed_by_net(net)
                self.by_net = False
                if mean <= SHUT:
                    self.shut, self.low = (0, 1), mean
                elif min(ratios) <= WINK:
                    eye = ratios.index(min(ratios))
                    self.shut, self.low = (eye,), ratios[eye]
                elif found:
                    self.shut, self.by_net = found, True
            else:
                value = sum(ratios[i] for i in self.shut) / len(self.shut)
                self.low = min(self.low, value)
                seen_open = net is not None and min(net[i] for i in self.shut) > SURE_OPEN
                if seen_open if self.by_net else reopened(value, self.low) or seen_open and value >= self.low + .04:
                    self.stage = "mouth"
        elif self.stage == "mouth":
            gap = mouth(points)
            if gap <= CALM:
                self.calm = True
            elif self.calm and gap >= GAPE:
                self.stage = "done"
        return self.stage
