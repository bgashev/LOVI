"""Маленькая сеть поз, обученная на твоей руке. Учится за доли секунды из кадров «Подстроить под руку»,
всё на компьютере. Без Qt: проверяется на числах."""
import json

import numpy as np

from .. import store
from . import custom

HIDDEN, STEPS, SURE = 24, 350, .9
REACH = 1.6                 # насколько дальше своих же примеров поза ещё считается этой


def features(world):
    local, up = custom.shape(world)
    return np.concatenate((local.reshape(-1), up)).astype(np.float64)


def _soft(z):
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def train(samples, seed=7):
    """samples: {название: [признаки кадра]}. None, если учиться не на чем: нужно хотя бы две позы по 8 кадров."""
    labels = [name for name, rows in samples.items() if len(rows) >= 8]
    if len(labels) < 2:
        return None
    rnd = np.random.default_rng(seed)
    base = np.array([row for name in labels for row in samples[name]])
    want = np.array([i for i, name in enumerate(labels) for _ in samples[name]])
    # кадры одной позы почти одинаковы: добавляем дрожь, иначе сеть запомнит их точь-в-точь
    x = np.concatenate([base] + [base + rnd.normal(0, .045, base.shape) for _ in range(6)])
    y = np.eye(len(labels))[np.tile(want, 7)]
    mean = x.mean(0)
    x = x - mean
    weight = 1 / y.sum(0)[y.argmax(1)]
    weight = (weight / weight.sum())[:, None]
    net = [rnd.normal(0, .2, (x.shape[1], HIDDEN)), np.zeros(HIDDEN), rnd.normal(0, .2, (HIDDEN, len(labels))), np.zeros(len(labels))]
    first, second = [np.zeros_like(p) for p in net], [np.zeros_like(p) for p in net]
    for step in range(1, STEPS + 1):
        w1, b1, w2, b2 = net
        mid = np.tanh(x @ w1 + b1)
        off = (_soft(mid @ w2 + b2) - y) * weight
        back = off @ w2.T * (1 - mid * mid)
        grads = [x.T @ back + 2e-3 * w1, back.sum(0), mid.T @ off + 2e-3 * w2, off.sum(0)]
        for i, g in enumerate(grads):
            first[i] = .9 * first[i] + .1 * g
            second[i] = .99 * second[i] + .01 * g * g
            net[i] = net[i] - .02 * (first[i] / (1 - .9 ** step)) / (np.sqrt(second[i] / (1 - .99 ** step)) + 1e-8)
    centres, radius = [], []
    for name in labels:
        rows = np.array(samples[name])
        centre = rows.mean(0)
        centres.append(centre)
        radius.append(max(1.0, float(np.quantile(np.linalg.norm(rows - centre, axis=1), .95)) * REACH))
    round_ = lambda a: np.round(a, 4).tolist()
    return {"labels": labels, "mean": round_(mean), "net": [round_(p) for p in net], "centres": round_(np.array(centres)), "radius": round_(np.array(radius))}


class Model:
    def __init__(self, data):
        self.labels = list(data["labels"])
        self.mean = np.array(data["mean"])
        self.w1, self.b1, self.w2, self.b2 = (np.array(p) for p in data["net"])
        self.centres, self.radius = np.array(data["centres"]), np.array(data["radius"])

    def guess(self, world):
        """Название позы или "", когда сеть не уверена или такого не видела."""
        row = features(world)
        p = _soft((np.tanh((row - self.mean) @ self.w1 + self.b1) @ self.w2 + self.b2)[None])[0]
        best = int(p.argmax())
        if p[best] < SURE or np.linalg.norm(row - self.centres[best]) > self.radius[best]:
            return ""
        return self.labels[best]


def path():
    return store.data_dir() / "visor_gestures.json"


def save(data):
    try:
        path().parent.mkdir(parents=True, exist_ok=True)
        path().write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def load():
    try:
        return Model(json.loads(path().read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None
