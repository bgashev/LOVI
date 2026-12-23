"""Рояль редактора: играет с любого места сразу, ноты готовятся чуть впереди игры."""
import threading

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from ..analysis.score import piano
from .model import Q

RATE = piano.RATE
BUFFER = int(RATE * .09) * 4
AHEAD = 5.0                  # на столько секунд вперёд готовим звуки
LOUD = {"ppp": .22, "pp": .29, "p": .38, "mp": .47, "mf": .57, "f": .70, "ff": .82, "fff": .92}


def loudness(score):
    """[(тик, сила)] по оттенкам; cresc. и dim. ведут к следующему."""
    out = [(0, .56)]
    marks = sorted((m for m in score.marks if m.kind == "dynam"), key=lambda m: m.t)
    for n, m in enumerate(marks):
        if m.text in LOUD:
            out.append((m.t, LOUD[m.text]))
        elif m.text.startswith(("cresc", "dim", "decresc")):
            after = next((LOUD[x.text] for x in marks[n + 1:] if x.text in LOUD), None)
            goal = after if after is not None else out[-1][1] + (.14 if m.text.startswith("cresc") else -.14)
            until = next((x.t for x in marks[n + 1:]), score.end)
            begin = out[-1][1]
            for k in range(1, 9):
                out.append((m.t + (until - m.t) * k // 9, begin + (goal - begin) * k / 9))
    return out


def notes(score, picked=None):
    """[(секунда, длительность, midi, сила)] всей пьесы по времени."""
    beat = 60 / score.bpm / Q
    levels, at = loudness(score), 0
    pedals = [*score.pedals, score.end]
    out, p = [], 0
    for e in sorted(score.events, key=lambda e: e.t):
        if picked is not None and e.id not in picked:
            continue
        while at + 1 < len(levels) and levels[at + 1][0] <= e.t:
            at += 1
        until = e.end
        if score.pedals:
            while p + 1 < len(pedals) and pedals[p] <= e.t:
                p += 1
            until = max(until, pedals[p] if pedals[p] > e.t else e.end)
        loud = e.loud or levels[at][1] - (.06 if e.staff else 0) + (.03 if e.t % (4 * Q) == 0 else 0)
        for k, pitch in enumerate(e.pitches):
            lead = k == (0 if e.staff else len(e.pitches) - 1)
            out.append((e.t * beat, (until - e.t) * beat * .98, pitch.midi, max(.12, min(.95, loud * (1 if lead else .84)))))
    return sorted(out)


class Piano(QObject):
    moved = Signal(float)        # секунда, что звучит сейчас
    stopped = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bank, self.tones = {}, {}
        self.sink = self.device = None
        self.queue, self.live = [], []       # впереди: (отсчёт, ключ); звучат: [начало, звук]
        self.at = self.zero = 0              # отсчёт микшера; отсчёт, где секунда begin
        self.begin, self.finish, self.on = 0.0, 0.0, False
        self.idle = 0
        self.lock, self.wake, self.alive = threading.Lock(), threading.Event(), True
        self.wanted = []
        self.timer = QTimer(self)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.flush)
        threading.Thread(target=self.prepare, daemon=True).start()

    # --- звуки готовятся в фоне ---
    @staticmethod
    def key(seconds, midi, loud):
        return midi, round(max(.1, seconds) * 10) / 10, round(loud * 20) / 20

    def prepare(self):
        while self.alive:
            self.wake.wait(1.0)
            self.wake.clear()
            while self.alive:
                with self.lock:
                    key = next((k for k in self.wanted if k not in self.tones), None)
                    if key is None:
                        self.wanted = []
                        break
                try:
                    self.bank = self.bank or piano.available()
                    made = piano.tone(key[0], key[1], key[2], self.bank) * .5 if self.bank else np.zeros((2, 8), np.float32)
                except Exception:
                    made = np.zeros((2, 8), np.float32)
                with self.lock:
                    self.tones[key] = made
                    while len(self.tones) > 700:
                        self.tones.pop(next(iter(self.tones)))

    def want(self, keys, first=False):
        with self.lock:
            self.wanted = [*keys, *self.wanted] if first else [*self.wanted, *keys]
        self.wake.set()

    # --- карта ---
    def open(self):
        if self.sink:
            return True
        card, form = QMediaDevices.defaultAudioOutput(), QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(2)
        form.setSampleFormat(QAudioFormat.Int16)
        if card.isNull() or not card.isFormatSupported(form):
            self.failed.emit("Нет устройства вывода звука")
            return False
        self.sink = QAudioSink(card, form, self)
        self.sink.setBufferSize(BUFFER)
        self.device = self.sink.start()
        if self.device is None:
            self.sink = None
            self.failed.emit("Не получилось открыть звук")
            return False
        self.at, self.idle = 0, 0
        self.timer.start()
        return True

    def close(self):
        self.timer.stop()
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
        self.sink = self.device = None
        self.live, self.queue = [], []

    def shutdown(self):
        self.alive = False
        self.wake.set()
        self.on = False
        self.close()

    # --- управление ---
    def ping(self, midis, loud=.6):
        """Нажать клавиши: ноту поставили или выбрали."""
        if self.on or not midis or not self.open():
            return
        keys = [self.key(.7, m, loud) for m in midis]
        self.want(keys, True)
        for one in self.live:                      # прошлая проба мягко уступает
            one[2] = min(one[2], self.at + int(.12 * RATE))
        self.queue = [(self.at, k) for k in keys]

    def play(self, line, begin, finish):
        """line — notes(); с секунды begin до finish."""
        if not self.open():
            return False
        self.live = []
        self.begin, self.finish = begin, finish
        line = [n for n in line if n[0] >= begin - .001]
        keys = [self.key(*n[1:]) for n in line]
        self.zero = self.at + int(.12 * RATE)
        self.queue = [(self.zero + int((n[0] - begin) * RATE), k) for n, k in zip(line, keys)]
        soon = [k for n, k in zip(line, keys) if n[0] < begin + AHEAD]
        self.want(soon, True)
        self.on = True
        return True

    def stop(self):
        if not self.on:
            return
        self.on, self.queue = False, []
        for one in self.live:                      # гасим коротко, без щелчка
            one[2] = min(one[2], self.at + int(.08 * RATE))
        self.stopped.emit()

    def where(self):
        """Секунда пьесы, которая слышна сейчас."""
        played = int(self.sink.processedUSecs() * RATE / 1e6) if self.sink else self.at
        return self.begin + max(0, played - self.zero) / RATE

    def flush(self):
        if not self.device:
            return
        size = self.sink.bytesFree() // 4
        if size >= 64:
            self.device.write(self.mix(size))
        if self.on:
            now = self.where()
            self.moved.emit(min(now, self.finish))
            if now >= self.finish + .05:
                self.on = False
                self.queue = []
                self.stopped.emit()
        self.idle = 0 if self.on or self.live or self.queue else self.idle + 1
        if self.idle > 400:                        # тишина три секунды: карту отпускаем
            self.close()

    def mix(self, size):
        out = np.zeros((2, size), np.float32)
        a, b = self.at, self.at + size
        waiting = []
        with self.lock:
            coming = []
            for start, key in self.queue:
                if start >= b:
                    if start < b + AHEAD * RATE and key not in self.tones:
                        coming.append(key)
                    waiting.append((start, key))
                elif key in self.tones:
                    late = max(start, a)           # звук не успел: вступит сейчас, а не пропадёт
                    self.live.append([late, self.tones[key], late + self.tones[key].shape[1]])
                elif a - start < RATE // 2:
                    waiting.append((start, key))
            self.queue = waiting
            known = set(self.wanted)
            self.wanted += [k for k in dict.fromkeys(coming) if k not in known]
        if coming:
            self.wake.set()
        left = []
        for one in self.live:
            start, tone, end = one
            stop = min(b, end, start + tone.shape[1])
            if stop > max(a, start):
                x, y = max(a, start), stop
                piece = tone[:, x - start:y - start]
                if end < start + tone.shape[1]:    # гаснет раньше срока
                    fade = np.clip((end - np.arange(x, y)) / (.08 * RATE), 0, 1)
                    piece = piece * fade
                out[:, x - a:y - a] += piece
            if end > b:
                left.append(one)
        self.live = left
        self.at = b
        # мягкий потолок вместо хрипа на громких аккордах
        out = np.where(np.abs(out) > .8, np.sign(out) * (.8 + .2 * np.tanh((np.abs(out) - .8) / .2)), out)
        return (out.T * 32767).astype("<i2").tobytes()
