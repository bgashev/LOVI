"""Тон и темп по отдельности, без Qt: растяжение по времени (WSOLA) и затем передискретизация.

На вход идёт звук файла как есть, на выход — столько, сколько должно прозвучать:
len(вход) / темп кадров, с высотой, умноженной на 2 ** (полутоны / 12)."""
import numpy as np

SIZE, HOP, SEEK = 2048, 1024, 512


class Shifter:
    def __init__(self, channels=2):
        self.channels = channels
        self.semitones, self.tempo = 0, 1.0
        self.window = np.hanning(SIZE + 1)[:-1].astype(np.float32)[:, None]
        self.reset()

    def set(self, semitones, tempo):
        semitones, tempo = max(-12, min(12, int(semitones))), max(.25, min(3.0, float(tempo)))
        if (semitones, tempo) != (self.semitones, self.tempo):
            self.semitones, self.tempo = semitones, tempo
            self.reset()

    @property
    def neutral(self):
        return not self.semitones and abs(self.tempo - 1) < .001

    def reset(self):
        empty = np.zeros((0, self.channels), np.float32)
        self.source, self.at, self.expect = empty, 0.0, None
        self.tail = np.zeros((SIZE - HOP, self.channels), np.float32)
        self.stretched, self.point = empty, 0.0

    def best(self, start):
        """Сдвиг начала куска, при котором он лучше всего продолжает предыдущий."""
        low = max(0, start - SEEK)
        area = self.source[low:start + SEEK + HOP].mean(axis=1)
        template = self.source[self.expect:self.expect + HOP].mean(axis=1)
        size = 1 << (len(area) + len(template)).bit_length()
        score = np.fft.irfft(np.fft.rfft(area, size) * np.conj(np.fft.rfft(template, size)),
                             size)[:len(area) - len(template) + 1]
        power = np.concatenate(([0.0], np.cumsum(area.astype(np.float64) ** 2)))
        power = power[len(template):] - power[:-len(template)]
        return low + int(np.argmax(score / np.sqrt(power + 1e-6)))

    def process(self, block):
        if self.neutral:
            return block
        pitch = 2 ** (self.semitones / 12)
        step = HOP * self.tempo / pitch  # на столько входа приходится HOP выхода
        self.source = np.concatenate((self.source, block))
        made = []
        while True:
            start = int(self.at)
            need = max(start + SEEK + SIZE, (self.expect or 0) + HOP)
            if len(self.source) < need:
                break
            begin = start if self.expect is None else self.best(start)
            frame = self.source[begin:begin + SIZE] * self.window
            if self.expect is None:  # самый первый кусок — без нарастания из тишины
                frame[:HOP] = self.source[begin:begin + HOP]
            frame[:SIZE - HOP] += self.tail
            made.append(frame[:HOP])
            self.tail = frame[HOP:].copy()
            self.expect = begin + HOP
            self.at += step
            drop = min(self.expect, max(0, int(self.at) - SEEK))
            if drop > 0:
                self.source = self.source[drop:]
                self.at -= drop
                self.expect -= drop
        if made:
            self.stretched = np.concatenate((self.stretched, *made))
        return self.resample(pitch)

    def resample(self, pitch):
        """Читаем растянутое с шагом pitch: высота меняется, длина приходит к нужной."""
        data = self.stretched
        count = max(0, int((len(data) - 3 - self.point) / pitch))
        if not count:
            return np.zeros((0, self.channels), np.float32)
        where = self.point + np.arange(count) * pitch + 1
        i = where.astype(np.int64)
        t = (where - i).astype(np.float32)[:, None]
        a, b, c, d = data[i - 1], data[i], data[i + 1], data[i + 2]
        out = b + .5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))
        self.point += count * pitch
        used = int(self.point)
        self.stretched, self.point = data[used:], self.point - used
        return np.clip(out, -1.0, 1.0).astype(np.float32)
