"""Рука в кадре: где ладонь и 21 точка на ней. Две маленькие сети MediaPipe (Apache 2.0) на onnxruntime.

Сначала сеть ладоней находит руку, потом сеть точек ведёт её из кадра в кадр по прошлому положению:
так быстрее и не дрожит. Кадры никуда не сохраняются."""
import math
from pathlib import Path

import numpy as np
from PIL import Image

from ..neural import device

HERE = Path(__file__).parent
PALM, HAND = 192, 224
# точки, по которым ставится рамка следующего кадра: запястье и основания пальцев
STEADY = (0, 1, 2, 3, 5, 6, 9, 10, 13, 14, 17, 18)
SURE = .5


def anchors():
    out = []
    for grid, count in ((24, 2), (12, 6)):
        for y in range(grid):
            for x in range(grid):
                out += [((x + .5) / grid, (y + .5) / grid)] * count
    return np.array(out, np.float32)


GPU = {"on": True}          # галочка «Считать на видеокарте» в настройках Visor


def _options():
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return options


def open_net(name):
    # сама проверит, что быстрее, видеокарта или процессор; на двух потоках: камера идёт всё время
    return device.Net(HERE / name, _options, on=lambda: GPU["on"], threads=2)


class Hand:
    """points — 21×2 в точках кадра, world — 21×3 в метрах от середины ладони, score — уверенность."""

    def __init__(self, points, world, score, hand=0.0):
        self.points, self.world, self.score = points, world, score
        # кадры зеркальные, поэтому сеть называет правую руку человека «левой» (значение ниже половины)
        self.right = hand < .5


class Roi:
    """Повёрнутый квадрат кадра, где лежит рука."""

    def __init__(self, cx, cy, size, angle):
        self.cx, self.cy, self.size, self.angle = cx, cy, size, angle

    def axes(self):
        c, s = math.cos(self.angle), math.sin(self.angle)
        return np.array([[c, -s], [s, c]], np.float32)


def roi_from(points, wrist, up, shift, scale):
    """Квадрат вокруг точек, повёрнутый так, чтобы от запястья к пальцам было «вверх»."""
    d = up - wrist
    angle = math.atan2(float(d[0]), float(-d[1]))
    r = Roi(0, 0, 0, angle).axes()
    turned = points @ r                      # в осях руки
    low, high = turned.min(0), turned.max(0)
    w, h = high - low
    centre = r @ ((low + high) / 2) + r @ np.array([0, shift * h], np.float32)
    return Roi(float(centre[0]), float(centre[1]), float(max(w, h) * scale), angle)


def overlap(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inner = max(x1 - x0, 0) * max(y1 - y0, 0)
    both = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inner
    return inner / both if both > 0 else 0


def same(one, two):
    """Это одна и та же рука: середины ладоней ближе половины ладони."""
    a, b = one[[0, 5, 9, 17]].mean(0), two[[0, 5, 9, 17]].mean(0)
    size = max(np.linalg.norm(one[9] - one[0]), np.linalg.norm(two[9] - two[0]))
    return bool(np.linalg.norm(a - b) < .6 * size)


class Tracker:
    def __init__(self, palm=None, hand=None):
        self.palm = palm or open_net("palm.onnx")
        self.hand = hand or open_net("hand.onnx")
        self.anchors = anchors()
        self.roi = None
        self.near = None            # вторая рука: где её ждать

    # --- поиск ладоней ---
    def palms(self, image, most=2):
        """Найденные руки: (рамка для сети точек, уверенность), самая уверенная первой."""
        width, height = image.size
        k = PALM / max(width, height)
        small = image.resize((max(round(width * k), 1), max(round(height * k), 1)), Image.BILINEAR)
        left, top = (PALM - small.width) // 2, (PALM - small.height) // 2
        canvas = Image.new("RGB", (PALM, PALM))
        canvas.paste(small, (left, top))
        blob = np.asarray(canvas, np.float32)[None] / 255
        boxes, scores = self.palm.run(["Identity", "Identity_1"], {self.palm.get_inputs()[0].name: blob})
        scores = 1 / (1 + np.exp(-np.clip(scores[0, :, 0], -60, 60)))
        side, pad = max(width, height), np.array([left, top], np.float32) / k
        found, seen = [], []
        for i in np.argsort(-scores):
            if scores[i] < SURE or len(found) >= most:
                break
            raw, anchor = boxes[0, i], self.anchors[i]
            centre = (raw[:2] / PALM + anchor) * side - pad
            size = raw[2:4] / PALM * side
            box = (*(centre - size / 2), *(centre + size / 2))
            if any(overlap(box, other) > .3 for other in seen):
                continue
            seen.append(box)
            keys = (raw[4:].reshape(7, 2) / PALM + anchor) * side - pad
            found.append((self._from_palm(centre, size, keys[0], keys[2]), float(scores[i])))
        return found

    @staticmethod
    def _from_palm(centre, size, wrist, middle):
        d = middle - wrist
        angle = math.atan2(float(d[0]), float(-d[1]))
        r = Roi(0, 0, 0, angle).axes()
        centre = centre + r @ np.array([0, -.5 * size[1]], np.float32)
        return Roi(float(centre[0]), float(centre[1]), float(max(size) * 2.6), angle)

    # --- точки ---
    def landmarks(self, image, roi):
        r = roi.axes()
        step = roi.size / HAND
        a, b = r * step
        origin = np.array([roi.cx, roi.cy], np.float32) - r @ np.array([roi.size / 2, roi.size / 2], np.float32)
        crop = image.transform((HAND, HAND), Image.AFFINE,
                               (float(a[0]), float(a[1]), float(origin[0]),
                                float(b[0]), float(b[1]), float(origin[1])), Image.BILINEAR)
        blob = np.asarray(crop, np.float32)[None] / 255
        points, score, side, world = self.hand.run(["Identity", "Identity_1", "Identity_2", "Identity_3"],
                                                   {self.hand.get_inputs()[0].name: blob})
        points = points[0].reshape(21, 3)[:, :2]
        world = world[0].reshape(21, 3).copy()
        world[:, :2] = world[:, :2] @ r.T
        back = (points - HAND / 2) * step @ r.T + np.array([roi.cx, roi.cy], np.float32)
        return Hand(back.astype(np.float32), world, float(score[0, 0]), float(side[0, 0]))

    @staticmethod
    def follow(points):
        return roi_from(points[list(STEADY)], points[0], (points[5] + 2 * points[9] + points[13]) / 4, -.1, 2.0)

    def find(self, image):
        """Главная рука кадра или None."""
        if self.roi is not None:
            hand = self.landmarks(image, self.roi)
            if hand.score >= SURE:
                self.roi = self.follow(hand.points)
                return hand
            self.roi = None
        for roi, _score in self.palms(image, 1):
            hand = self.landmarks(image, roi)
            if hand.score >= SURE:
                self.roi = self.follow(hand.points)
                return hand
        return None

    def second(self, image, first, look):
        """Вторая рука кадра или None. first — главная; look — пора ли искать заново по всему кадру."""
        if first is None:
            self.near = None
            return None
        if self.near is not None:
            hand = self.landmarks(image, self.near)
            if hand.score >= SURE and not same(hand.points, first.points):
                self.near = self.follow(hand.points)
                return hand
            self.near = None
        if look:
            for roi, _score in self.palms(image, 2):
                hand = self.landmarks(image, roi)
                if hand.score >= SURE and not same(hand.points, first.points):
                    self.near = self.follow(hand.points)
                    return hand
        return None

    def swap(self):
        """Вторая рука становится главной."""
        self.roi, self.near = self.near, self.roi

    def both(self, image):
        """Все руки кадра (до двух): для жеста «два кулака»."""
        hands = [self.landmarks(image, roi) for roi, _ in self.palms(image, 2)]
        return [h for h in hands if h.score >= SURE]
