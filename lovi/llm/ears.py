"""Микрофон для диктовки: захват через Qt, распознавание в фоновом потоке."""
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication

from . import hear, hearing
from .. import journal

KINDS = {"UInt8": (np.uint8, 128, 128.0), "Int16": (np.int16, 0, 32768.0),
         "Int32": (np.int32, 0, 2147483648.0), "Float": (np.float32, 0, 1.0)}


def mono16k(raw, kind, channels, rate):
    """Сырые байты микрофона → моно float 16 кГц."""
    dtype, zero, scale = KINDS[kind]
    data = np.frombuffer(raw, dtype=dtype).astype(np.float32)
    data = (data - zero) / scale
    data = data[:data.size // channels * channels].reshape(-1, channels).mean(axis=1)
    if rate != hear.RATE and data.size:
        count = int(round(data.size * hear.RATE / rate))
        data = np.interp(np.arange(count) * rate / hear.RATE, np.arange(data.size), data)
    return data.astype(np.float32)


def allowed(parent, then):
    """На Mac сначала разрешение на микрофон; then(True/False)."""
    try:
        from PySide6.QtCore import QMicrophonePermission
        app, permission = QApplication.instance(), QMicrophonePermission()
        state = app.checkPermission(permission)
        if state == Qt.PermissionStatus.Undetermined:
            return app.requestPermission(permission, parent, lambda answer: then(
                app.checkPermission(permission) == Qt.PermissionStatus.Granted))
        return then(state == Qt.PermissionStatus.Granted)
    except (ImportError, AttributeError, TypeError):
        return then(True)


class Ears(QObject):
    level = Signal(float)
    words = Signal(list, list)
    ready = Signal()
    finished = Signal(str, str)  # текст, ошибка

    # Модель речи одна на всю программу: чат и «Диктовка везде» раньше держали по своей копии
    # (по полгигабайта каждая), и первая диктовка после включения долго грузилась заново.
    _model = None
    _lock = threading.Lock()
    _alive = []

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.dictation = self.thread = None
        self.stopping, self.cancelled = threading.Event(), threading.Event()
        self.tail = b""
        Ears._alive.append(self)

    @property
    def recognizer(self):
        return Ears._model

    @recognizer.setter
    def recognizer(self, value):
        Ears._model = value

    @property
    def lock(self):
        return Ears._lock

    @property
    def listening(self):
        return self.source is not None

    @property
    def busy(self):
        return bool(self.thread and self.thread.is_alive())

    def warm(self, folder):
        """Загрузить модель заранее, пока человек ещё не нажал микрофон."""
        if self.recognizer is not None or Ears.warming:
            return
        Ears.warming = True

        def load():
            try:
                with self.lock:
                    if self.recognizer is None:
                        self.recognizer = hearing.opened(folder)
            except Exception:
                journal.note()
            finally:
                Ears.warming = False

        threading.Thread(target=load, daemon=True).start()

    warming = False

    def start(self, folder, device=None):
        """Пишем сразу, модель подгружается в фоне: первые слова не теряются.
        device — выбранный микрофон; нет его (или отключили) — берём системный."""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        if self.busy:   # прошлая фраза ещё дописывается: второй поток рядом только путает
            return self.finished.emit("", "Ещё дописываю прошлую фразу, подожди секунду")
        self.close_microphone()   # прошлая запись не закрыта: не оставляем её открытой
        if device is None or device.isNull():
            device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return self.finished.emit("", "Микрофон не найден")
        form = QAudioFormat()
        form.setSampleRate(hear.RATE)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        if not device.isFormatSupported(form):
            form = device.preferredFormat()
        self.form = (form.sampleFormat().name, form.channelCount(), form.sampleRate())
        self.step_bytes = form.bytesPerFrame()
        self.folder = folder
        self.dictation = hear.Dictation(self.recognize)
        self.stopping = threading.Event()   # свой флаг на каждую запись: старый поток не оживает
        self.cancelled = threading.Event()
        self.tail = b""
        self.source = QAudioSource(device, form, self)
        self.pipe = self.source.start()
        if self.pipe is None:
            self.source = None
            return self.finished.emit("", "Не получилось открыть микрофон")
        self.pipe.readyRead.connect(self.read)
        self.thread = threading.Thread(target=self.work, args=(folder, self.dictation, self.cancelled,
                                                               self.stopping), daemon=True)
        self.thread.start()

    def recognize(self, audio):
        """Модель берём в момент вызова: пока шла диктовка, её мог выгрузить таймер памяти."""
        model = Ears._model
        if model is None:
            with self.lock:
                if Ears._model is None:
                    Ears._model = hearing.opened(self.folder)
                model = Ears._model
        return model(audio)

    def read(self):
        if not self.source:
            return
        raw = self.tail + bytes(self.pipe.readAll())
        whole = len(raw) // self.step_bytes * self.step_bytes
        self.tail = raw[whole:]
        chunk = mono16k(raw[:whole], *self.form)
        if chunk.size:
            self.dictation.feed(chunk)
            self.level.emit(float(np.sqrt(np.mean(chunk ** 2))))

    def close_microphone(self):
        if self.source:
            self.read()
            self.source.stop()
            self.source.deleteLater()
            self.source = None

    def stop(self):
        """Дочитать последнюю фразу и отдать текст."""
        self.close_microphone()
        self.stopping.set()

    def cancel(self):
        self.cancelled.set()
        self.close_microphone()
        self.stopping.set()

    def work(self, folder, dictation, cancelled, stopping):
        try:
            with self.lock:
                if self.recognizer is None:
                    self.recognizer = hearing.opened(folder)
            self.ready.emit()
            wait, fails = .45, 0
            while not stopping.wait(wait):
                began = time.monotonic()
                try:
                    firm, draft = dictation.step()
                    fails = 0
                except Exception:   # одно неудачное прочтение не должно рвать всю диктовку
                    fails += 1
                    if fails >= 4:
                        raise
                    continue
                if not cancelled.is_set():
                    self.words.emit(firm, draft)
                # долгое прочтение — дольше пауза: процессор нужен ещё окну и созвону
                wait = max(.45, (time.monotonic() - began) * .6)
            if cancelled.is_set():
                return
            try:
                firm, draft = dictation.step(final=True)
            except Exception:
                firm = list(dictation.done)
            self.words.emit(firm, draft)
            self.finished.emit(" ".join(firm), "")
        except Exception as error:  # поток не должен умирать молча
            if not cancelled.is_set():
                self.finished.emit("", str(error) or "Распознавание не получилось")

    def forget(self):
        """Освободить память модели, если никто другой сейчас ею не пользуется."""
        if any(item.busy or item.listening for item in Ears._alive):
            return
        if self.lock.acquire(blocking=False):   # идёт загрузка — не выгружаем из-под неё
            try:
                model, self.recognizer = self.recognizer, None
                if hasattr(model, "close"):
                    model.close()
            finally:
                self.lock.release()
