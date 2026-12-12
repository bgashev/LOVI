"""Метроном: тихий щелчок на каждую долю, на первую — выше. Играет поверх трека."""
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
