"""Голосовое → текст: слушает та же модель, что и диктовка, прямо на этом компьютере."""
import io
import os
import wave

from PySide6.QtCore import QObject

from ..toolbox import Work


def words_of(data, recognize):
    """WAV → текст."""
    from ..llm import ears, hear
    with wave.open(io.BytesIO(data)) as file:
        kind = {1: "UInt8", 2: "Int16", 4: "Int32"}[file.getsampwidth()]
        audio = ears.mono16k(file.readframes(file.getnframes()), kind, file.getnchannels(), file.getframerate())
    reading = hear.Dictation(recognize)
    reading.feed(audio)
    return " ".join(reading.step(final=True)[0]).strip()


class Transcriber(QObject):
    """Очередь голосовых: по одному, чтобы не душить компьютер."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.queue, self.now = page, [], None
        self.work = Work(self)
        self.work.finished.connect(self.done)

    def ask(self, message):
        dictate = self.page.dictate
        if message.get("hearing") or message.get("heard"):
            return
        if not dictate.model():
            return dictate.offer()
        message["hearing"] = True
        self.queue.append(message)
        self.page.reload()
        self.step()

    def step(self):
        if self.now is not None or not self.queue:
            return
        from ..llm import ears
        dictate = self.page.dictate
        dictate.rest.stop()
        if dictate.ears is None:
            dictate.ears = ears.Ears(dictate)
            dictate.ears.level.connect(lambda level: setattr(dictate.button, "level", level))
            dictate.ears.words.connect(dictate.words)
            dictate.ears.ready.connect(lambda: self.page.say("Слушаю…"))
            dictate.ears.finished.connect(dictate.heard)
        model = dictate.ears
        model.folder = os.path.dirname(dictate.model())
        self.now = self.queue.pop(0)
        data = self.now["data"]
        self.work.start(lambda progress, cancelled: words_of(data, model.recognize))

    def done(self, words, error, stopped):
        message, self.now = self.now, None
        if message is not None:
            message.pop("hearing", None)
            if error:
                self.page.say(f"Не получилось расшифровать: {error}")
            elif not stopped:
                message["heard"] = words or "Слов не разобрать"
            self.page.reload()
        self.page.dictate.rest.start()
        self.step()
