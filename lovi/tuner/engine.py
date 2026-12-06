"""Высота звука и нота: алгоритм YIN на чистом numpy, без нейросетей и скачивания."""
import math

import numpy as np

RATE = 16000
NAMES = ("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")
A4 = 440.0
LOW_A4, HIGH_A4 = 430, 450

# инструмент: подпись, струны (имя, номер MIDI)
INSTRUMENTS = {
    "chrom": ("Хроматический", ()),
    "guitar": ("Гитара", (("E2", 40), ("A2", 45), ("D3", 50), ("G3", 55), ("B3", 59), ("E4", 64))),
    "bass": ("Бас", (("E1", 28), ("A1", 33), ("D2", 38), ("G2", 43))),
    "uke": ("Укулеле", (("G4", 67), ("C4", 60), ("E4", 64), ("A4", 69))),
    "violin": ("Скрипка", (("G3", 55), ("D4", 62), ("A4", 69), ("E5", 76))),
}
WORDS = {"гитар": "guitar", "бас": "bass", "укулеле": "uke", "скрипк": "violin"}


def frequency(midi, a4=A4):
    return a4 * 2 ** ((midi - 69) / 12)


def note_of(freq, a4=A4):
    """(название, октава, отклонение в центах, номер MIDI) для частоты."""
    exact = 69 + 12 * math.log2(freq / a4)
    midi = round(exact)
    return NAMES[midi % 12], midi // 12 - 1, (exact - midi) * 100, midi


def label(midi):
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def nearest(midi_exact, strings):
    """Индекс ближайшей струны или -1."""
    if not strings:
        return -1
    return min(range(len(strings)), key=lambda i: abs(strings[i][1] - midi_exact))


def pitch(samples, rate=RATE, low=40.0, high=1400.0, threshold=.14):
    """Частота в герцах и уверенность 0..1; (0, 0) — звука с понятной высотой нет."""
    x = np.asarray(samples, np.float32)
    x = x - x.mean()
    if x.size < 1024 or float(np.sqrt(np.mean(x * x))) < .008:
        return 0.0, 0.0
    tau_max = min(int(rate / low), x.size // 2)
    tau_min = max(2, int(rate / high))
    window = x.size - tau_max
    head = x[:window]
    size = 1 << (x.size + window).bit_length()
    corr = np.fft.irfft(np.fft.rfft(x, size) * np.conj(np.fft.rfft(head, size)), size)[:tau_max + 1]
    sq = np.concatenate(([0.0], np.cumsum(x.astype(np.float64) ** 2)))
    taus = np.arange(tau_max + 1)
    diff = sq[window] + (sq[taus + window] - sq[taus]) - 2 * corr
    diff[0] = 0
    running = np.cumsum(diff[1:])
    cmnd = np.ones(tau_max + 1)
    cmnd[1:] = diff[1:] * taus[1:] / np.maximum(running, 1e-12)
    pick = 0
    tau = tau_min
    while tau < tau_max - 1:
        if cmnd[tau] < threshold:
            while tau + 1 < tau_max and cmnd[tau + 1] < cmnd[tau]:
                tau += 1
            pick = tau
            break
        tau += 1
    if not pick:
        return 0.0, 0.0
    a, b, c = cmnd[pick - 1], cmnd[pick], cmnd[min(pick + 1, tau_max)]
    shift = (a - c) / (2 * (a - 2 * b + c)) if (a - 2 * b + c) else 0.0
    return rate / (pick + shift), float(max(0.0, 1 - b))


class Reading:
    """Сглаженные показания: нота держится, пока звук есть, и мягко гаснет после него."""

    def __init__(self, a4=A4):
        self.a4, self.freq, self.midi, self.cents = a4, 0.0, 0, 0.0
        self.needle, self.lock, self.recent = 0.0, 0.0, []

    def feed(self, freq, clarity):
        if freq > 0 and clarity > .6:
            self.recent = (self.recent + [freq])[-5:]
            self.freq = float(np.median(self.recent))
            _, _, self.cents, self.midi = note_of(self.freq, self.a4)
            self.lock = min(1.0, self.lock + .25)
        else:
            self.lock = max(0.0, self.lock - .06)
            if self.lock == 0:
                self.freq, self.recent = 0.0, []

    def step(self, dt):
        """Стрелка с лёгкой пружиной: к цели за доли секунды."""
        target = self.cents if self.freq else 0.0
        self.needle += (target - self.needle) * min(1.0, dt * 14)

    @property
    def sounding(self):
        return self.freq > 0

    @property
    def inside(self):
        return self.sounding and abs(self.cents) < 5
