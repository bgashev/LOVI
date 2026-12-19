"""Звук метронома Audio Editor: «Тугой» — шумовой стук без высоты тона, чтобы не спорить с музыкой.
Сильная доля ярче и громче, слабая темнее и тише."""
import numpy as np
from scipy.signal import butter, sosfilt

from .core import RATE

_cache = {}


def _env(n, decay, attack):
    t = np.arange(n) / RATE
    return np.minimum(1, t / attack) * np.exp(-t * decay)


def _filter(x, kind, freq):
    return sosfilt(butter(4, freq, btype=kind, fs=RATE, output="sos"), x)


def beat(strong):
    """Один щелчок: float32, моно."""
    if strong in _cache:
        return _cache[strong]
    n, k = int(.08 * RATE), 1.0 if strong else .8
    body = _filter(np.random.default_rng(5).standard_normal(n), "band", [900 * k, 2500 * k]) * _env(n, 90, .001)
    top = _filter(np.random.default_rng(9).standard_normal(n), "high", 6000 * k) * _env(n, 220, .0004)
    x = body / np.abs(body).max() + (.3 if strong else .24) * top / np.abs(top).max()
    _cache[strong] = (x / np.abs(x).max() * (.92 if strong else .55)).astype(np.float32)
    return _cache[strong]


def track(samples, bpm, beats=4, level=.6):
    """Дорожка щелчков на всю длину: с нуля, по долям темпа, первая доля такта сильная."""
    out = np.zeros(samples, np.float32)
    step = RATE * 60.0 / max(20.0, bpm)
    i = 0
    while True:
        at = int(round(i * step))
        if at >= samples:
            break
        click = beat(i % beats == 0) * level
        end = min(samples, at + len(click))
        out[at:end] += click[:end - at]
        i += 1
    return out
