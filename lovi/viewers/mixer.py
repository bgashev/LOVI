"""Ровная подача звука, без Qt: запас вперёд, мягкие края и своя громкость.

Плеер отдаёт звук кусками и по своим часам, карта забирает по своим. Между ними стоит запас: пауза его не
выбрасывает, поэтому сколько ни нажимай, карта не остаётся без данных. Любой обрыв (пауза, перемотка,
запас кончился) звучит спадом в сотую секунды, а не щелчком."""
import threading

import numpy as np

LEAD, BAND = .15, .06           # запас, с; насколько он вправе гулять, прежде чем подправим ход на один отсчёт


class Mixer:
    def __init__(self, rate=48000):
        self.rate, self.edge = rate, rate // 100
        self.lock, self.goal = threading.Lock(), 1.0
        self.volume, self.playing, self.ending = 1.0, False, False
        self.blocks, self.count, self.head = [], 0, 0
        self.env, self.filling, self.level, self.cutting = 0.0, True, LEAD, False

    def hold(self, playing, ending=False):
        """Пауза или игра; ending — файл кончился, доигрываем остаток."""
        with self.lock:
            self.playing, self.ending = playing or ending, ending

    def clear(self):
        """Перемотка: старое затихает, дальше ждём новое."""
        with self.lock:
            keep = self._take(min(self.count, round(self.env * self.edge)))
            self.blocks, self.count, self.head = [keep], len(keep), 0
            self.cutting, self.filling, self.level = len(keep) > 0, len(keep) == 0, LEAD
            self.env = self.env if len(keep) else 0.0

    def feed(self, block):
        with self.lock:
            if len(block) < 2:
                return
            if not self.filling and self.playing and not self.ending:
                self.level += (self.count / self.rate - self.level) * .02
                step = -1 if self.level > LEAD + BAND else 1 if self.level < LEAD - BAND else 0
                if step:                # часы плеера и карты чуть расходятся: растягиваем кусок на один отсчёт
                    at = np.linspace(0, len(block) - 1, len(block) + step)
                    block = np.stack([np.interp(at, np.arange(len(block)), block[:, c]) for c in (0, 1)], 1).astype(np.float32)
            self.blocks.append(block)
            self.count += len(block)
            spare = self.count - self.rate          # не копим больше секунды
            if spare > 0:
                self._take(spare)

    def _take(self, n):
        out, left = [], n
        while left > 0 and self.blocks:
            piece = self.blocks[0][self.head:self.head + left]
            out.append(piece)
            left -= len(piece)
            self.head += len(piece)
            if self.head >= len(self.blocks[0]):
                self.blocks.pop(0)
                self.head = 0
        self.count -= n - left
        return np.concatenate(out) if out else np.zeros((0, 2), np.float32)

    @property
    def quiet(self):
        return self.env <= 0 and (not self.playing or self.ending and not self.count)

    def pull(self, n):
        """Следующие n кадров для карты; когда играть нечего — тишина."""
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            if self.filling and self.playing and (self.count >= LEAD * self.rate or self.ending and self.count):
                self.filling = False
            if self.env <= 0 and self.playing and not self.filling and not self.ending and self.count > LEAD * 3 * self.rate:
                self._take(self.count - round(LEAD * self.rate))        # карта долго просыпалась: лишнее не тянем за собой всю песню
            short = self.count - n < self.edge
            if self.cutting or not self.playing or self.filling or short:       # к тишине
                size = min(n, self.count, int(np.ceil(self.env * self.edge)) if not (self.ending and self.playing) else self.count)
                if self.env <= 0 and not (self.ending and self.playing and not self.filling):
                    size = 0
                if size:
                    data = self._take(size)
                    if self.ending and self.playing:
                        shape = np.minimum(1.0, (np.arange(size, 0, -1) + self.count) / self.edge)
                        shape = np.minimum(shape, self.env + np.arange(1, size + 1) / self.edge)
                        self.env = float(shape[-1]) if self.count else 0.0
                    else:
                        shape = np.maximum(0.0, self.env - np.arange(1, size + 1) / self.edge)
                        self.env = float(shape[-1])
                    out[:size] = data * shape[:, None]
                if self.env <= 1e-6 or not self.count:
                    self.env, self.cutting = 0.0, False
                    if self.playing:
                        self.filling = True
            else:
                data = self._take(n)
                shape = np.minimum(1.0, self.env + np.arange(1, n + 1) / self.edge)
                self.env = float(shape[-1])
                out[:] = data * shape[:, None]
            if self.volume != self.goal or self.goal != 1.0:
                far = self.goal - self.volume
                way = np.clip(np.arange(1, n + 1) / (self.edge * 2), 0, abs(far)) * np.sign(far) + self.volume
                self.volume = self.goal if n and abs(way[-1] - self.goal) < 1e-6 else float(way[-1]) if n else self.volume
                out *= way[:, None].astype(np.float32)
        return out
