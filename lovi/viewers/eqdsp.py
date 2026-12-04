"""Семиполосный эквалайзер без Qt: фильтр с линейной фазой, свёртка через FFT (numpy)."""
import numpy as np

BANDS = (60, 150, 400, 1000, 2400, 6000, 15000)
NAMES = ("60", "150", "400", "1k", "2.4k", "6k", "15k")
LIMIT = 12.0
PRESETS = {
    "Ровно": (0, 0, 0, 0, 0, 0, 0),
    "Бас": (7, 5, 2, 0, 0, 0, 0),
    "Голос в фильмах": (-4, -2, 0, 3, 4, 2, -1),
    "Вечер: без грохота": (-8, -5, -1, 1, 2, 0, -2),
    "Ярче": (0, 0, -1, 0, 2, 4, 5),
    "Теплее": (3, 3, 1, 0, -1, -3, -4),
    "Рок": (5, 3, -2, -1, 1, 3, 4),
}
TAPS = 4096


def curve(gains, frequencies):
    """Усиление в дБ на частотах: плавно между полосами по логарифму."""
    points = np.log10(BANDS)
    return np.interp(np.log10(np.maximum(frequencies, 1.0)), points, gains)


class Equalizer:
    def __init__(self, rate=48000, channels=2):
        self.rate, self.channels = rate, channels
        self.set((0,) * len(BANDS))

    def set(self, gains):
        self.gains = tuple(max(-LIMIT, min(LIMIT, float(g))) for g in gains)
        size = TAPS * 4
        frequencies = np.fft.rfftfreq(size, 1 / self.rate)
        db = curve(self.gains, frequencies) - max(0.0, max(self.gains)) * .6  # запас от перегруза
        impulse = np.fft.irfft(10 ** (db / 20), size)
        taps = np.roll(impulse, TAPS // 2)[:TAPS] * np.hanning(TAPS)
        self.taps = taps.astype(np.float32)
        self.spectrum, self.size = None, 0
        if not hasattr(self, "tail"):
            self.reset()

    def reset(self):
        self.tail = np.zeros((TAPS - 1, self.channels), np.float32)

    @property
    def flat(self):
        return not any(self.gains)

    def process(self, block):
        """block: (кадры, каналы) float32 → столько же кадров."""
        if not len(block):
            return block
        length = len(block) + TAPS - 1
        size = 1 << (length - 1).bit_length()
        if size != self.size:
            self.spectrum, self.size = np.fft.rfft(self.taps, size)[:, None], size
        mixed = np.fft.irfft(np.fft.rfft(block, size, axis=0) * self.spectrum, size,
                             axis=0)[:length].astype(np.float32)
        mixed[:TAPS - 1] += self.tail
        self.tail = mixed[len(block):].copy()
        return np.clip(mixed[:len(block)], -1.0, 1.0)
