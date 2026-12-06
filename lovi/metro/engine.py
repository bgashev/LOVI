"""Движок метронома без Qt: 10 синтезированных звуков и счёт по сэмплам.

render(n) отдаёт следующие n сэмплов. Щелчки ставятся в точные позиции, поэтому темп не плывёт,
а смена BPM, звука и долей работает на лету, со следующего щелчка."""
import time

import numpy as np

SR = 44100
TAIL = SR // 2
SOUNDS = (("click", "Клик"), ("wood", "Дерево"), ("tick", "Механика"), ("cowbell", "Колокол"),
          ("hat", "Хай-хэт"), ("sticks", "Палочки"), ("kick", "Бочка"), ("bell", "Звоночек"),
          ("beep", "Электро"), ("marimba", "Маримба"))
NAMES = dict(SOUNDS)
SIGNATURES = ((2, 4), (3, 4), (4, 4), (5, 4), (6, 8), (7, 8), (9, 8), (12, 8))
SUBS = (("1", "Целые", 1), ("2", "Восьмые", 2), ("3", "Триоли", 3), ("4", "Шестнадцатые", 4))
TEMPOS = ((60, "Largo"), (66, "Larghetto"), (76, "Adagio"), (108, "Andante"), (120, "Moderato"),
          (156, "Allegro"), (176, "Vivace"), (200, "Presto"), (400, "Prestissimo"))
LOW, HIGH = 20, 300
GAIN = {3: 1.0, 2: .78, 1: .58, "sub": .3}
PITCH = {3: 1.4, 2: 1.2, 1: 1.0, "sub": .92}


def tempo_name(bpm):
    return next(name for top, name in TEMPOS if bpm < top)


def _t(length):
    return np.arange(int(SR * length)) / SR


def _env(t, decay, attack=.0008):
    return np.minimum(t / attack, 1.0) * np.exp(-t * decay)


def _noise(length, seed=7):
    return np.random.default_rng(seed).uniform(-1, 1, int(SR * length))


def _highpass(x, amount=.95):
    out = np.empty_like(x)
    prev_x = prev_y = 0.0
    for i, value in enumerate(x):   # короткие звуки: цикл дёшев и считается один раз
        prev_y = amount * (prev_y + value - prev_x)
        prev_x = value
        out[i] = prev_y
    return out


def synth(name, pitch=1.0):
    """Один щелчок: массив float32, пик около 1."""
    if name == "click":
        t = _t(.05)
        x = np.sin(2 * np.pi * 1700 * pitch * t) * _env(t, 110)
    elif name == "wood":
        t = _t(.12)
        x = (np.sin(2 * np.pi * 820 * pitch * t) + .5 * np.sin(2 * np.pi * 1640 * pitch * t)) \
            * _env(t, 48)
    elif name == "tick":
        t = _t(.09)
        x = (np.sin(2 * np.pi * 950 * pitch * t) * .7 + _noise(.09) * .5) * _env(t, 65, .0004)
        x = np.convolve(x, np.ones(3) / 3, mode="same")
    elif name == "cowbell":
        t = _t(.28)
        wave = np.sign(np.sin(2 * np.pi * 562 * pitch * t)) + np.sign(np.sin(2 * np.pi * 845 * pitch * t))
        x = np.convolve(wave, np.ones(6) / 6, mode="same") * _env(t, 14)
    elif name == "hat":
        t = _t(.07)
        x = _highpass(_noise(.07, 3), .93) * _env(t, 62, .0003)
    elif name == "sticks":
        t = _t(.06)
        x = (_highpass(_noise(.06, 5), .8) * .8 + np.sin(2 * np.pi * 3100 * pitch * t) * .5) \
            * _env(t, 85, .0003)
    elif name == "kick":
        t = _t(.2)
        sweep = 55 * pitch + 110 * np.exp(-t * 28)
        x = np.sin(2 * np.pi * np.cumsum(sweep) / SR) * _env(t, 16, .001)
    elif name == "bell":
        t = _t(.45)
        x = (np.sin(2 * np.pi * 1568 * pitch * t) + .55 * np.sin(2 * np.pi * 2349 * pitch * t)
             + .3 * np.sin(2 * np.pi * 3136 * pitch * t)) * _env(t, 9)
    elif name == "beep":
        t = _t(.07)
        x = np.sign(np.sin(2 * np.pi * 1000 * pitch * t)) * .6 * _env(t, 30, .0006)
    elif name == "marimba":
        t = _t(.3)
        x = (np.sin(2 * np.pi * 523 * pitch * t) + .35 * np.sin(2 * np.pi * 523 * 4 * pitch * t)
             * np.exp(-t * 40)) * _env(t, 11, .002)
    else:
        raise KeyError(name)
    peak = float(np.abs(x).max()) or 1.0
    return (x / peak).astype(np.float32)


_cache = {}


def click(name, level):
    key = (name, level)
    if key not in _cache:
        _cache[key] = synth(name, PITCH[level]) * GAIN[level]
    return _cache[key]


def default_accents(beats, unit):
    levels = [1] * beats
    levels[0] = 3
    if unit == 8 and beats % 3 == 0 and beats > 3:   # 6/8, 9/8, 12/8: опорные доли по три
        for i in range(3, beats, 3):
            levels[i] = 2
    return levels


class Engine:
    def __init__(self):
        self.bpm, self.beats, self.unit = 100, 4, 4
        self.accents = default_accents(4, 4)
        self.sub, self.sound, self.volume = 1, "click", .8
        self.play_bars, self.mute_bars = 0, 0          # «тихие такты»: играть N, молчать M
        self.climb_bars, self.climb_step, self.climb_to = 0, 5, 160   # ускорение
        self.reset()

    def reset(self):
        self.beat = self.sub_at = self.bar = 0
        self.until, self.written = 0.0, 0
        self.tail = np.zeros(TAIL, np.float32)
        self.events = []
        self.started = time.monotonic()

    # --- настройки на лету ---
    def set_bpm(self, value):
        self.bpm = int(max(LOW, min(HIGH, round(value))))

    def set_signature(self, beats, unit):
        self.beats, self.unit = max(1, min(16, beats)), unit
        self.accents = default_accents(self.beats, self.unit)

    def set_beats(self, beats):
        beats = max(1, min(16, beats))
        old = self.accents
        self.beats = beats
        self.accents = [old[i] if i < len(old) else 1 for i in range(beats)]

    def cycle(self, index):
        """Щелчок по доле: сильная → средняя → слабая → тишина."""
        if 0 <= index < len(self.accents):
            self.accents[index] = {3: 2, 2: 1, 1: 0, 0: 3}[self.accents[index]]

    def silent_bar(self):
        total = self.play_bars + self.mute_bars
        return bool(self.mute_bars and total and self.bar % total >= self.play_bars)

    # --- звук ---
    def tick_length(self):
        return SR * 60.0 / self.bpm / self.sub

    def fire(self, out, at):
        level = self.accents[self.beat % len(self.accents)] if self.sub_at == 0 else "sub"
        self.events.append((self.written + at, self.beat, self.sub_at, self.bar, level))
        if level and not self.silent_bar():
            sound = click(self.sound, level) * (self.volume ** 1.6)
            end = min(len(out), at + len(sound))
            out[at:end] += sound[:end - at]
        self.sub_at += 1
        if self.sub_at >= self.sub:
            self.sub_at = 0
            self.beat += 1
            if self.beat >= self.beats:
                self.beat = 0
                self.bar += 1
                if self.climb_bars and self.bar % self.climb_bars == 0 and self.bpm < self.climb_to:
                    self.bpm = min(self.climb_to, self.bpm + self.climb_step)

    def render(self, n):
        out = np.zeros(n + TAIL, np.float32)
        out[:TAIL] += self.tail
        pos = self.until
        while pos < n:
            self.fire(out, int(pos))
            pos += self.tick_length()
        self.until = pos - n
        self.tail = out[n:].copy()
        self.written += n
        del self.events[:-96]
        return np.clip(out[:n], -1, 1)

    def pcm(self, n):
        return (self.render(n) * 32767).astype("<i2")

    def where(self, played):
        """Что звучит сейчас: (доля, подъём, такт, секунд с щелчка) или None до первого."""
        found = None
        for event in self.events:
            if event[0] <= played:
                found = event
        if not found:
            return None
        start, beat, sub, bar, level = found
        return beat, sub, bar, (played - start) / SR


def tap_tempo(times, now, window=2.0):
    """Темп по нажатиям «Тап»: (новый список, bpm или None)."""
    times = [t for t in times if now - t < window] + [now]
    if len(times) < 2:
        return times, None
    gaps = [b - a for a, b in zip(times, times[1:])]
    return times, max(LOW, min(HIGH, round(60 / (sum(gaps) / len(gaps)))))
