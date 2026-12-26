"""Звуки остальных инструментов редактора: голос, флейта, гитара, бас и ударные. Считаются на месте,
без записей: это честный черновой звук, чтобы услышать партитуру целиком."""
import functools

import numpy as np

from ..analysis.score.piano import RATE
from .model import DRUMS, KIT

# гласная «а»: полосы, в которых голос звенит (частота, ширина, сила)
VOWEL = {"high": ((850, 110, 1.0), (1250, 130, .55), (2900, 220, .32), (3900, 260, .16)),
         "low": ((660, 90, 1.0), (1080, 110, .6), (2550, 200, .3), (3300, 250, .14))}
PAN = {"voice": 0, "voice2": .2, "man": 0, "man2": .2, "soprano": -.35, "alto": -.12, "tenor": .12, "bassvoice": .35, "flute": -.2, "guitar": .25, "bassguitar": 0, "drums": 0}


def _noise(n, seed):
    return np.random.default_rng(seed).standard_normal(n).astype(np.float32)


def _band(wave, low, high):
    """Оставить полосу частот."""
    line = np.fft.rfft(wave)
    freq = np.fft.rfftfreq(len(wave), 1 / RATE)
    line *= 1 / (1 + (low / np.maximum(freq, 1)) ** 6) / (1 + (freq / high) ** 6)
    return np.fft.irfft(line, len(wave)).astype(np.float32)


def _swell(n, attack, release, seconds):
    t = np.arange(n) / RATE
    return (np.clip(t / attack, 0, 1) * np.clip((seconds + release - t) / release, 0, 1)) ** 1.3


def _sung(key, midi, seconds, loud):
    kind = VOWEL["low" if key in ("tenor", "bassvoice", "man", "man2") else "high"]
    n = int((seconds + .18) * RATE)
    t, base, out = np.arange(n) / RATE, 440 * 2 ** ((midi - 69) / 12), np.zeros(n)
    crowd = 1 if key in ("voice", "voice2", "man", "man2") else 3                         # партия хора — несколько человек
    for man in range(crowd):
        rng = np.random.default_rng(midi * 7 + man)
        wave = np.clip((t - .25) / .4, 0, 1) * .006 * np.sin(2 * np.pi * (5.3 + man * .23) * t + rng.uniform(0, 6))
        phase = 2 * np.pi * np.cumsum(base * (1 + wave + (man - 1) * .0022 * (crowd > 1) - .02 * np.exp(-t * 22))) / RATE
        for k in range(1, min(40, int(9000 / base)) + 1):
            f = k * base
            tone = sum(force / (1 + ((f - at) / wide) ** 2) for at, wide, force in kind) + .22 / k
            out += np.sin(k * phase + rng.uniform(0, 6)) * tone / k ** (.75 - .3 * loud)
    out += _band(_noise(n, midi), 1500, 6000) * .02
    return out * _swell(n, .07, .18, seconds) / crowd ** .6 * .3


def _flute(midi, seconds, loud):
    n = int((seconds + .12) * RATE)
    t, base = np.arange(n) / RATE, 440 * 2 ** ((midi - 69) / 12)
    wave = np.clip((t - .3) / .4, 0, 1) * np.sin(2 * np.pi * 5 * t)
    phase = 2 * np.pi * np.cumsum(base * (1 + .003 * wave)) / RATE
    out = sum(np.sin(k * phase) * force for k, force in ((1, 1), (2, .3 + .3 * loud), (3, .12 + .1 * loud), (4, .04)) if k * base < 14000)
    out = out * (1 + .12 * wave) + _band(_noise(n, midi), base * .9, base * 4 + 900) * (.05 + .1 * np.exp(-t * 18))
    return out * _swell(n, .05, .12, seconds) * .34


def _string(midi, seconds, loud, bright, hold):
    """Щипок: колебание бегает по струне и тускнеет с каждым проходом."""
    base = 440 * 2 ** ((midi - 69) / 12)
    period = max(8, int(RATE / base))
    n = int(min(6.0, max(seconds, .1) + .35) * RATE)
    line = _noise(period, midi).astype(np.float64)
    for _ in range(max(1, int((1 - bright - .25 * loud) * 9))):
        line = (line + np.roll(line, 1)) / 2
    pick = max(1, period // 7)                                 # место щипка убирает часть обертонов
    line = line - np.roll(line, pick)
    line /= np.abs(line).max() + 1e-9
    rows, keep = [], .5 ** (period / RATE / (hold * 2 ** ((52 - midi) / 24)))
    for _ in range(n // period + 2):
        rows.append(line)
        line = keep * ((1 - .5 * bright) * line + .5 * bright * line + 0) if bright >= 1 else keep * (.5 + .45 * bright) * line + \
            keep * (.5 - .45 * bright) * np.roll(line, 1)
    raw = np.concatenate(rows)
    drift = (.5 - .45 * bright)                                # усреднение чуть удлиняет период: возвращаем строй
    where = np.arange(n) * (base * (period + drift) / RATE)
    where = where[where < len(raw) - 1]
    out = np.interp(where, np.arange(len(raw)), raw)
    t = np.arange(len(out)) / RATE
    return out * np.clip((max(seconds, .1) + .3 - t) / .22, 0, 1) * np.clip(t / .002, 0, 1)


def _drum(place, loud):
    gm = DRUMS.get(place, DRUMS[min(DRUMS, key=lambda p: abs(p - place))])[0]
    long = {49: 2.2, 51: 1.4, 42: .12, 44: .1, 38: .3, 37: .12, 35: .4, 36: .4}.get(gm, .55)
    n = int(long * RATE)
    t = np.arange(n) / RATE
    if gm in (35, 36):
        out = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 11) + _band(_noise(n, 1), 1500, 6000) * np.exp(-t * 240) * .5
        return out * .95
    if gm == 38:
        return (_band(_noise(n, 2), 900, 9000) * np.exp(-t * 17) * .5 + np.sin(2 * np.pi * 186 * t) * np.exp(-t * 26) * .6)
    if gm == 37:
        return np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 90) * .5 + _band(_noise(n, 3), 2000, 7000) * np.exp(-t * 120) * .5
    if gm in (43, 45, 47, 50):
        base = {43: 82, 45: 104, 47: 132, 50: 168}[gm]
        return np.sin(2 * np.pi * (base * t + 3.5 * (1 - np.exp(-t * 22)))) * np.exp(-t * 7) * .8 + _band(_noise(n, gm), 700, 4000) * np.exp(-t * 70) * .25
    metal = sum(np.sign(np.sin(2 * np.pi * f * t + k)) for k, f in enumerate((2071, 3127, 3817, 4513, 5419, 6263))) / 6
    dull = {42: 48, 44: 60, 51: 4.2, 49: 2.4}[gm]
    out = _band((metal * (.7 if gm == 51 else .4) + _noise(n, gm) * (.25 if gm == 51 else .5)).astype(np.float32), 5200, 15000)
    if gm == 51:
        out = out * .7 + np.sin(2 * np.pi * 5100 * t) * np.exp(-t * 30) * .3
    return out * np.exp(-t * dull) * np.clip(t / .001, 0, 1) * {42: .55, 44: .45, 51: .4, 49: .75}[gm]


@functools.lru_cache(maxsize=500)
def one(key, midi, seconds, loud):
    """Одна нота (2, N). У ударных midi — номер ступени на стане."""
    if key == "drums":
        out = _drum(midi, loud) * .55
    elif key == "guitar":
        out = _string(midi, seconds, loud, .55, 1.6) * .34
        out = out + _band(out.astype(np.float32), 90, 260) * .6            # корпус
    elif key == "bassguitar":
        out = _band(_string(midi, seconds, loud, .1, 1.4).astype(np.float32), 30, 1400) * .85
    elif key == "flute":
        out = _flute(midi, seconds, loud)
    else:
        out = _sung(key, midi, seconds, loud)
    out = np.asarray(out, np.float32) * (.3 + .95 * loud) ** 1.5
    angle = (PAN.get(key, 0) + 1) * np.pi / 4
    return np.stack([out * np.cos(angle), out * np.sin(angle)]).astype(np.float32) * 1.2


def place_of(gm):
    """Ударный по номеру General MIDI → ступень на стане."""
    return KIT.get(gm) or KIT[min(KIT, key=lambda k: abs(k - gm))]
