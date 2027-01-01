"""Диктовка прямо в поле сообщения: та же модель речи, что в LOVI AI, всё считает этот компьютер."""
import math
import os
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor

from ..toolbox import Work
from ..toolparts import painter
from ..widgets import T
from .draw import Round


class Mic(Round):
    """Пока слушает, значок превращается в живые столбики."""

    def __init__(self, parent, slot):
        super().__init__(parent, "wave", "Диктовать текст", slot, 32)
        self.live, self.level = False, 0.0

    def paintEvent(self, event):
        if not self.live:
            return super().paintEvent(event)
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.setBrush(QColor("#FFFFFF"))
        now, middle = time.monotonic(), self.height() / 2
        for i, share in enumerate((.5, .8, 1.0, .8, .5)):
            high = 4 + min(14.0, self.level * 90) * share + 3 * abs(math.sin(now * 7 + i))
            p.drawRoundedRect(QRectF(self.width() / 2 - 10 + i * 4.4, middle - high / 2, 2.6, high), 1.3, 1.3)


class Dictation(QObject):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.ears, self.before, self.ask = page, None, "", None
        self.button = Mic(page, self.toggle)
        self.fetching = Work(self)
        self.fetching.progress.connect(self.progress)
        self.fetching.finished.connect(self.fetched)
        self.beat = QTimer(self)
        self.beat.setInterval(40)
        self.beat.timeout.connect(self.button.update)
        self.rest = QTimer(self)              # модель речи держим в памяти ещё три минуты
        self.rest.setSingleShot(True)
        self.rest.setInterval(180_000)
        self.rest.timeout.connect(lambda: self.ears and self.ears.forget())

    @property
    def listening(self):
        return self.button.live

    def store(self):
        from ..llm import store
        return store.Store(self.page.box.host.settings.get("llm_folder") or None)

    def model(self):
        from ..llm import hear
        return self.store().path(hear.KEY)

    def toggle(self):
        if self.listening:
            self.page.say("Дочитываю…")
            return self.ears.stop()
        if self.fetching.running or (self.ears and self.ears.busy):
            return
        if not self.model():
            return self.offer()
        from ..llm import ears
        ears.allowed(self.page, self.start)

    def start(self, granted):
        if not granted:
            return self.page.say("Нет доступа к микрофону: разреши его в настройках")
        if self.ears is None:
            from ..llm import ears
            self.ears = ears.Ears(self)
            self.ears.level.connect(lambda level: setattr(self.button, "level", level))
            self.ears.words.connect(self.words)
            self.ears.ready.connect(lambda: self.page.say("Слушаю…"))
            self.ears.finished.connect(self.heard)
        self.rest.stop()
        self.before = self.page.field.text().rstrip()
        self.live(True)
        self.page.field.setFocus()
        self.page.say("Говори. Enter — готово, Esc — отмена")
        self.ears.start(os.path.dirname(self.model()))

    def live(self, on):
        self.button.live, self.button.level = on, 0.0
        self.button.update()
        self.beat.start() if on else self.beat.stop()
        field = self.page.field
        field.setReadOnly(on)
        field.setPlaceholderText("Говори…" if on else "Сообщение")
        self.page.fit_field()

    def put(self, words):
        field = self.page.field
        field.setText(f"{self.before} {words}".strip()[:field.maxLength()])
        self.page.send_btn.glyph = "up" if field.text().strip() else "mic"
        self.page.send_btn.update()
        self.page.fit_field()

    def words(self, firm, draft):
        if self.listening:
            self.put(" ".join([*firm, *draft]).strip())

    def heard(self, words, problem):
        if not self.listening:
            return
        self.ears.close_microphone()
        self.live(False)
        self.put(words)
        self.page.say(problem or ("" if words else "Ничего не расслышал, попробуй ещё раз"))
        self.page.field.setFocus()
        self.rest.start()

    def cancel(self):
        if self.listening:
            self.ears.cancel()
            self.live(False)
            self.put("")
            self.page.say("")
            self.rest.start()

    # --- модели ещё нет ---
    def offer(self):
        from types import SimpleNamespace

        from ..llm import hear, speechask
        ask = self.ask = speechask.SpeechAsk(SimpleNamespace(stack=self.page))

        def accept():
            ask.start()
            self.fetching.start(lambda progress, cancelled: self.store().download(hear.KEY, progress, cancelled))

        ask.accepted.connect(accept)
        ask.cancelled.connect(self.fetching.cancel)

    def window(self):
        from shiboken6 import isValid
        return self.ask if self.ask is not None and isValid(self.ask) else None

    def progress(self, share, caption):
        if self.window():
            self.ask.progress(share)
        self.page.say(f"{caption} · {share:.0%}")

    def fetched(self, _, error, stopped):
        if self.window():
            self.ask.finish(error)
        self.ask = None
        self.page.say("" if stopped else error or "Готово: нажми на волну и говори")
