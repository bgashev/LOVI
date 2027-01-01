"""Звук для записи экрана в Windows: то, что играет в колонках, и микрофон (WASAPI)."""
import sys
import threading
import time
import wave

import numpy as np
from .. import journal

RATE = 48000
BLOCK = 4800  # 0,1 с


def library():
    if sys.platform != "win32":
        return None
    try:
        import soundcard
        return soundcard
    except Exception:
        return None


def microphones():
    """[(номер, название)]; первым — тот, что выбран в системе."""
    card = library()
    if not card:
        return []
    try:
        main = card.default_microphone()
        found = [(str(main.id), main.name)]
        found += [(str(m.id), m.name) for m in card.all_microphones() if str(m.id) != str(main.id)]
        return found
    except Exception:
        return []


def system_available():
    card = library()
    if not card:
        return False
    try:
        return card.default_speaker() is not None
    except Exception:
        return False


class Tap:
    """Пишет один источник в WAV. Время первого отсчёта нужно, чтобы свести с картинкой."""

    def __init__(self, path, kind, device=""):
        self.path, self.kind, self.device = path, kind, device
        self.stop_flag = threading.Event()
        self.started, self.level, self.problem, self.frames = None, 0.0, "", 0
        self.threads = [threading.Thread(target=self.record, daemon=True)]
        if kind == "system":  # без играющего звука колонки молчат и захват встаёт
            self.threads.append(threading.Thread(target=self.silence, daemon=True))
        for thread in self.threads:
            thread.start()

    def silence(self):
        try:
            card = library()
            quiet = np.zeros((BLOCK, 2), np.float32)
            with card.default_speaker().player(RATE, channels=2) as player:
                while not self.stop_flag.is_set():
                    player.play(quiet)
        except Exception:
            journal.note()

    def record(self):
        try:
            card = library()
            if self.kind == "system":
                speaker = card.default_speaker()
                source = card.get_microphone(str(speaker.id), include_loopback=True)
            else:
                source = card.get_microphone(self.device) if self.device \
                    else card.default_microphone()
            with source.recorder(RATE, channels=2, blocksize=BLOCK) as recorder, \
                    wave.open(self.path, "wb") as out:
                out.setnchannels(2)
                out.setsampwidth(2)
                out.setframerate(RATE)
                while not self.stop_flag.is_set():
                    data = recorder.record(BLOCK // 2)
                    if self.started is None:
                        self.started = time.monotonic() - len(data) / RATE
                    if data.ndim == 1:
                        data = np.repeat(data[:, None], 2, axis=1)
                    data = data[:, :2]
                    self.level = float(np.abs(data).max()) if len(data) else 0.0
                    out.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
                    self.frames += len(data)
        except Exception as problem:
            self.problem = str(problem)[:120] or type(problem).__name__

    def stop(self):
        self.stop_flag.set()
        for thread in self.threads:
            thread.join(3)
