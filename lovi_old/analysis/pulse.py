"""Метроном: тихий щелчок на каждую долю, на первую — выше. Играет поверх трека.

Щёлкает по ровной сетке одного среднего темпа (весь трек или выбранный отрывок), а не по
каждой найденной доле: найденные доли гуляют вместе с живым исполнением, и метроном «плыл»."""
import bisect
import math
import os
import struct
import wave

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect

RATE = 44100


def click(path, pitch, loud):
    """Короткий щелчок: затухающий синус."""
    n = int(RATE * .06)
    data = b"".join(struct.pack("<h", int(32767 * loud * math.exp(-i / (RATE * .012))
                                          * math.sin(2 * math.pi * pitch * i / RATE)))
                    for i in range(n))
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(data)


def steady(beats, bars=(), size=4, start=None, end=None, duration=None):
    """Ровная сетка долей одного среднего темпа на отрезке [start, end] (по умолчанию весь трек).

    Средний шаг и сдвиг сетки подбираются по найденным долям (медиана, потом прямая по
    наименьшим квадратам: пропущенная или лишняя доля темп не сбивает). Первая доля такта — от
    ближайшего найденного начала такта. Возвращает (времена, номера долей с 1)."""
    beats = sorted(float(b) for b in beats)
    lo = 0.0 if start is None else float(start)
    hi = (duration if end is None else end)
    hi = float(hi) if hi is not None else (beats[-1] if beats else 0.0)
    inside = [b for b in beats if lo - .05 <= b <= hi + .05]
    if len(inside) < 4:   # в отрывке мало долей: темп берём по всему треку
        inside = beats
    if len(inside) < 2:
        return list(beats), [1] * len(beats)
    gaps = sorted(b - a for a, b in zip(inside, inside[1:]) if b > a)
    if not gaps:
        return list(beats), [1] * len(beats)
    period = gaps[len(gaps) // 2]
    first = inside[0]
    ks = [round((b - first) / period) for b in inside]
    n = len(ks)
    mean_k, mean_t = sum(ks) / n, sum(inside) / n
    spread = sum((k - mean_k) ** 2 for k in ks)
    if spread > 0:
        period = sum((k - mean_k) * (t - mean_t) for k, t in zip(ks, inside)) / spread
    offset = mean_t - period * mean_k   # время доли с номером k = offset + period * k
    if start is None:   # весь трек: от первой найденной доли до последней, без щелчков в тишине
        lo = max(lo, beats[0] - .05)
    if end is None:
        hi = min(hi, beats[-1] + .05)
    if period <= .05:   # больше 1200 ударов в минуту не бывает: сетке не верим
        return list(beats), [1] * len(beats)
    k_lo = math.ceil((lo - .02 - offset) / period)
    k_hi = math.floor((hi + .02 - offset) / period)
    ks = range(k_lo, k_hi + 1)
    times = [round(offset + period * k, 4) for k in ks]
    size = max(1, int(size or 4))
    bars = sorted(float(b) for b in bars or ())
    anchor = next((b for b in bars if b >= lo - .05), bars[-1] if bars else None)
    k_one = round((anchor - offset) / period) if anchor is not None else k_lo
    numbers = [(k - k_one) % size + 1 for k in ks]
    return times, numbers


def tempo(times):
    """Средний темп сетки, ударов в минуту."""
    if len(times) < 2:
        return 0.0
    return 60 * (len(times) - 1) / (times[-1] - times[0])


def number_at(times, numbers, at):
    """Номер доли сетки, на которой стоит бегунок."""
    i = bisect.bisect_right(times, at + .02) - 1
    return numbers[i] if 0 <= i < len(numbers) else 1


class Metronome:
    """Щёлкает, когда бегунок переходит на новую долю. Выключен, пока не включат."""

    def __init__(self, folder, parent):
        self.on, self.last, self.sounds = False, -1, []
        for name, pitch, loud in (("strong", 1500, .55), ("weak", 1000, .4)):
            path = os.path.join(folder, f"click-{name}.wav")
            try:
                click(path, pitch, loud)
                effect = QSoundEffect(parent)
                effect.setSource(QUrl.fromLocalFile(path))
                effect.setVolume(.7)
                self.sounds.append(effect)
            except OSError:
                self.sounds = []
                break

    def reset(self, at=None, beats=()):
        self.last = -1 if at is None else bisect.bisect_right(beats, at + .02) - 1

    def follow(self, at, beats, number):
        """number — какая это доля такта (с 1). Щёлкаем только на новой доле."""
        if not self.on or len(self.sounds) < 2:
            return
        done = bisect.bisect_right(beats, at + .02) - 1
        if done != self.last:
            if 0 <= done - self.last <= 2:
                self.sounds[0 if number == 1 else 1].play()
            self.last = done
