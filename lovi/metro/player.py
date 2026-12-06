"""Звук метронома через Qt. Один общий проигрыватель: окно инструмента и плашка в чате
управляют одним и тем же метрономом."""
import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from .engine import SR, Engine

FRAME = 4                       # 2 канала × 16 бит
BUFFER = int(SR * .09) * FRAME  # около 90 мс: быстро отзывается и не трещит


class Player(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.engine = Engine()
        self.sink = self.device = None
        self.on = False
        self.problem = ""
        self.timer = QTimer(self)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.flush)

    def start(self):
        if self.on:
            return True
        card = QMediaDevices.defaultAudioOutput()
        fmt = QAudioFormat()
        fmt.setSampleRate(SR)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.Int16)
        if card.isNull():
            self.problem = "Нет устройства вывода звука"
            return False
        if not card.isFormatSupported(fmt):
            self.problem = "Звуковая карта не берёт стерео 44,1 кГц"
            return False
        self.engine.reset()
        self.sink = QAudioSink(card, fmt, self)
        self.sink.setBufferSize(BUFFER)
        self.device = self.sink.start()
        if self.device is None:
            self.problem = "Не получилось открыть звук"
            return False
        self.problem, self.on = "", True
        self.flush()
        self.timer.start()
        self.changed.emit()
        return True

    def stop(self):
        if not self.on:
            return
        self.on = False
        self.timer.stop()
        self.sink.stop()
        self.sink.deleteLater()
        self.sink = self.device = None
        self.changed.emit()

    def toggle(self):
        self.stop() if self.on else self.start()
        return self.on

    def flush(self):
        if not self.on or self.device is None:
            return
        frames = self.sink.bytesFree() // FRAME
        if frames < 64:
            return
        mono = self.engine.pcm(frames)
        self.device.write(np.repeat(mono, 2).tobytes())

    def position(self):
        """Что звучит прямо сейчас (с поправкой на буфер звуковой карты) или None."""
        if not self.on or self.sink is None:
            return None
        played = int(self.sink.processedUSecs() * SR / 1_000_000)
        return self.engine.where(played)


_shared = []


def shared():
    if not _shared:
        _shared.append(Player())
    return _shared[0]


KEYS = ("bpm", "beats", "unit", "sub", "sound", "volume", "play_bars", "mute_bars", "climb_bars",
        "climb_step", "climb_to")


def restore(settings):
    """Вернуть настройки с прошлого раза (один раз за запуск)."""
    player = shared()
    if getattr(player, "restored", False):
        return player
    player.restored = True
    saved = settings.get("metro") or {}
    engine = player.engine
    for key in KEYS:
        if key in saved:
            setattr(engine, key, saved[key])
    if isinstance(saved.get("accents"), list) and len(saved["accents"]) == engine.beats:
        engine.accents = [int(a) for a in saved["accents"]]
    return player


def remember(settings):
    engine = shared().engine
    settings["metro"] = {**{key: getattr(engine, key) for key in KEYS}, "accents": list(engine.accents)}
    try:
        from .. import store
        store.save_settings(settings)
    except OSError:
        pass
