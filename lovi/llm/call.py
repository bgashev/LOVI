"""«Созвон»: говоришь — отвечает голосом. Слушаю → думаю → отвечаю, и снова слушаю.

Всё на этом компьютере: распознавание речи, текстовая модель и голос."""
import math
import os
import queue
import random
import re
import threading
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..typeface import DISPLAY
from ..widgets import T
from . import lens, ears, hear, media, orbs, persona, skills, voices
from .voicedock import Dock
from .voicer import Voicer

HUSH = 1.3       # секунд тишины после слов — человек договорил
DOTS = 420
RULE = ("Сейчас это голосовой разговор: отвечай коротко, одним-тремя предложениями, живой речью, "
        "без списков, разметки, ссылок и эмодзи.")
ENDS = re.compile(r"(?<=[.!?…])\s+|\n+")


def take(buffer):
    """Из потока ответа забрать законченные предложения: (готовые, остаток)."""
    parts = ENDS.split(buffer)
    return [clean(p) for p in parts[:-1] if clean(p)], parts[-1]


def clean(text):
    """Разметку вслух не читаем."""
    return re.sub(r"[*_#`>|]+", "", text).strip(" -•\t")


from .minicall import MiniCall


class CallView(QWidget):
    piece = Signal(str)
    spoken = Signal(int, str)
    thought = Signal(int, str)

    def __init__(self, page):
        super().__init__(page.stack)
        self.page = page
        self.veil = 1.0            # проявление: созвон вырастает на месте чата, а не отдельным окном
        self.setFocusPolicy(Qt.StrongFocus)
        page.stack.installEventFilter(self)
        self.dots = [[random.random(), random.random(), random.random() * 6.28] for _ in range(DOTS)]
        self.phase, self.caption, self.line = "off", "", ""
        self.pondering = self.spin = 0.0  # для фигур персон: доля раздумья и поворот
        self.volume = self.shown = 0.0
        self.muted = False
        self.turn = 0              # номер реплики: опоздавшее от прошлой не звучит
        self.cancel = threading.Event()
        self.voicer = None
        self.voicer_lock = threading.RLock()
        self.player = self.output = None
        self.players, self.queued = None, None   # два плеера: следующая фраза грузится заранее
        self.last_tick, self.k = time.monotonic(), 1.0
        self.waiting = []          # готовые WAV по порядку
        self.todo = queue.Queue()
        self.buffer = ""
        self.writing = self.voicing = False
        self.heard_at = 0.0
        self.words = False
        self.mute_btn = lens.Capsule("Выключить микрофон", self.toggle_mute, "", "mic", 38)
        self.end_btn = lens.Capsule("Закончить", self.finish, "ink", "close", 38)
        self.dock = Dock(self, (self.mute_btn, self.end_btn))
        self.dock.picked.connect(self.switch_voice)
        self.dock.paced.connect(self.set_pace)
        self.dock.felt.connect(self.page.set_emotion)
        self.ball = None           # где сейчас рой: (высота центра, радиус)
        self.piece.connect(self.on_piece)
        self.spoken.connect(self.on_voice)
        self.thought.connect(self.on_thought)
        self.ears = ears.Ears(self)
        self.ears.level.connect(self.on_level)
        self.ears.words.connect(self.on_words)
        self.ears.finished.connect(self.on_heard)
        self.clock = QTimer(self)
        self.clock.setInterval(33)   # 30 кадров: на 60 экран на процессоре съедал звук голоса
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- начало и конец ----------------------------------------------------------------
    def missing(self):
        page = self.page
        if not page.models.path(hear.KEY):
            return "Сначала скачай распознавание речи: нажми микрофон рядом с полем."
        if not page.model or not page.models.path(page.model):
            return "Сначала скачай текстовую модель."
        if not self.voice_key():
            return "Сначала скачай голос в разделе «Голос» (клон для созвона не годится)."
        return ""

    def voice_key(self, text=""):
        from .aloud import voice_key
        return voice_key(self.page, text)

    def named(self):
        """Имена есть только у десяти голосов Supertonic."""
        return self.voice_key() == "supertonic"

    def set_pace(self, value):
        self.page.set_speech(value)
        if self.voicer:
            self.voicer.speed = value  # следующая фраза уже в новом темпе

    def switch_voice(self, number):
        self.page.set_voice(number)
        if self.voicer:
            self.voicer.sid = number
        if self.phase in ("off", "closing") or self.writing:
            return  # идёт ответ: следующая фраза прозвучит уже новым голосом
        self.ears.cancel()
        self.halt_audio()
        if self.page.persona.calling():
            return self.say(self.page.persona.meeting.question())  # тот же вопрос новым голосом
        item = self.page.persona.book.active
        text = voices.hello(number, self.page.emotion, item and item["name"])
        self.say(text, "Знакомлюсь")

    def say(self, text, caption=""):
        """Произнести готовую фразу и снова слушать."""
        self.turn += 1
        turn = self.turn
        self.waiting.clear()
        self.phase, self.volume = "think", 0.0
        self.caption = caption or ("Спрашиваю" if self.page.persona.calling() else "Отвечаю")
        self.line = text[-200:] if self.page.persona.calling() else ""
        self.writing, self.voicing = False, True

        def work():
            try:
                self.spoken.emit(turn, self.speak(text, lambda: turn != self.turn))
                self.spoken.emit(turn, "")
            except Exception as error:
                self.spoken.emit(turn, "!" + str(error))

        threading.Thread(target=work, daemon=True).start()

    def begin(self):
        page = self.page
        if not page.models.path(hear.KEY):
            return page.ask_speech()
        if not page.model or not page.models.path(page.model):
            page.status_line.setText("Для созвона нужна текстовая модель: выбери и скачай её.")
            return page.open_models("text")
        if not self.voice_key():
            return page.ask_voice(self.begin, only=("supertonic",))   # голоса LOVI: скачать
        problem = self.missing()
        if problem:
            return page.status_line.setText(problem)
        ears.allowed(self, self.start)

    def start(self, granted):
        if not granted:
            return self.page.status_line.setText("Нет доступа к микрофону: разреши его в настройках.")
        self.cancel = threading.Event()
        self.todo = queue.Queue()
        self.muted = False
        self.mute_btn.setText("Выключить микрофон")
        self.setGeometry(self.page.stack.rect())
        self.ball = None
        self.dock.show_voice(self.page.voice_no, self.named(), self.page.speech,
                             self.page.emotion)
        self.since = time.monotonic()
        self.mini = getattr(self, "mini", None) or MiniCall(self)
        self.veil = 0.0
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        self.page.forget_ears.stop()
        threading.Thread(target=self.warm_voice, daemon=True).start()
        if self.page.persona.calling():  # знакомство: первым спрашиваю я
            return self.say(self.page.persona.meeting.question())
        self.listen()

    def warm_voice(self):
        key = self.voice_key()
        if not key:
            return
        self.voicer_for(key).warm()

    def voicer_for(self, key):
        folder = str(self.page.models.place(key))
        with self.voicer_lock:
            if not self.voicer or self.voicer.folder != folder:
                if self.voicer:
                    self.voicer.close()
                self.voicer = Voicer(folder, self.page.voice_no, self.page.speech)
            return self.voicer

    def finish(self):
        if not self.clock.isActive():
            return
        if getattr(self, "mini", None) is not None:
            self.mini.leave()
        self.cancel.set()
        self.turn += 1
        self.phase = "off"
        self.ears.cancel()
        self.stop_voice()
        self.clock.stop()
        self.hide()
        self.page.idle.start(180 * 1000)
        if self.page.persona.calling():
            self.page.persona.meeting.way = "text"  # положил трубку: дальше в чате
        self.page.show_chat()

    def stop_voice(self):
        self.halt_audio()
        with self.voicer_lock:
            if self.voicer:
                self.voicer.close()
                self.voicer = None

    # --- слушаю ------------------------------------------------------------------------
    def listen(self):
        if not self.isVisible():
            return
        self.phase, self.line, self.words = "listen", "", False
        self.caption = "Микрофон выключен" if self.muted else "Слушаю"
        self.heard_at = time.monotonic()
        if not self.muted:
            if self.ears.busy:  # прошлое прослушивание ещё дочитывается
                return QTimer.singleShot(100, self.listen)
            self.ears.start(os.path.dirname(self.page.models.path(hear.KEY)))

    def on_level(self, level):
        self.volume = min(1.0, level * 9)
        if level > hear.QUIET * 1.5:
            self.heard_at = time.monotonic()

    def on_words(self, firm, draft):
        if self.phase == "listen":
            self.words = bool(firm or draft)
            self.line = " ".join([*firm, *draft])[-160:]

    def toggle_mute(self):
        self.muted = not self.muted
        self.mute_btn.setText("Включить микрофон" if self.muted else "Выключить микрофон")
        if self.phase == "listen":
            if self.muted:
                self.ears.cancel()
                self.caption, self.line, self.volume = "Микрофон выключен", "", 0.0
            else:
                self.listen()

    # --- думаю -------------------------------------------------------------------------
    def on_heard(self, text, error):
        self.ears.close_microphone()
        if self.phase not in ("listen", "closing"):
            return
        if error:
            self.caption, self.line, self.phase = "Не получилось", error, "stuck"
            return
        text = text.strip()
        if not text:
            return self.listen()
        self.ask(text)

    def ask(self, text):
        from .page import spoken as turns
        page = self.page
        host = page.persona
        if host.calling():
            host.answer(text)
            if host.calling():
                self.say(host.meeting.question())
            return
        host.learn(text)
        steps = skills.understand(text, page.earlier_files())
        if steps:  # дело для инструмента: там бывают плашки, их нажимают руками
            self.finish()
            return page.run_steps(text, steps)
        self.phase, self.caption, self.line, self.volume = "think", "Думаю", f"«{text[-150:]}»", 0.0
        self.turn += 1
        turn = self.turn
        if not page.chat["messages"]:
            page.chat["title"] = text[:60]
        page.chat["messages"].append({"role": "user", "content": text, "shown": text})
        rule = RULE + (" " + voices.persona(page.voice_no, page.emotion, not host.book.active)
                       if self.named() else "")
        history = [{"role": "system", "content": page.system_prompt() + "\n\n" + rule}] + turns(page.chat["messages"])
        self.buffer, self.answer = "", ""
        self.writing, self.voicing = True, False
        path, server, cancel = page.models.path(page.model), page.server, self.cancel
        page.idle.stop()
        todo = self.todo = queue.Queue()

        def stale():
            return cancel.is_set() or turn != self.turn

        def write():
            try:
                server.await_warm(path, lambda *_: None, stale)
                server.start(path, lambda *_: None, stale)
                server.chat(history, False, lambda _, piece: piece and self.piece.emit(f"{turn}:{piece}"),
                            stale)
                self.thought.emit(turn, "")
            except Exception as error:
                self.thought.emit(turn, str(error) or "модель не ответила")

        def voice():
            while not stale():
                try:
                    phrase = todo.get(timeout=.2)
                except queue.Empty:
                    continue
                if phrase is None:
                    return self.spoken.emit(turn, "")
                try:
                    self.spoken.emit(turn, self.speak(phrase, stale))
                except Exception as error:
                    return self.spoken.emit(turn, "!" + str(error))

        self.voicing = True
        for job in (write, voice):
            threading.Thread(target=job, daemon=True).start()

    def speak(self, phrase, stale=None):
        key = self.voice_key(phrase)
        if not key:
            raise RuntimeError("нет голоса с казахским: скачай «Қазақша»")
        voicer = self.voicer_for(key)
        if key == "supertonic":
            phrase = voices.tone(voices.pronounce(phrase), self.page.emotion)
        voicer.sid, voicer.speed = self.page.voice_no, self.page.speech
        return voicer.say(phrase, stale)

    def on_piece(self, packed):
        turn, _, piece = packed.partition(":")
        if int(turn) != self.turn:
            return
        self.answer += piece
        ready, self.buffer = take(self.buffer + piece)
        for phrase in ready:
            self.todo.put(phrase)
        self.line = clean(self.answer)[-200:]

    def on_thought(self, turn, error):
        """Модель дописала ответ."""
        if turn != self.turn:
            return
        self.writing = False
        if clean(self.buffer):
            self.todo.put(clean(self.buffer))
        self.todo.put(None)
        self.buffer = ""
        messages = self.page.chat["messages"]
        if self.answer.strip():
            messages.append({"role": "assistant", "content": self.answer.strip(), "thought": ""})
        elif messages and messages[-1]["role"] == "user":
            messages.pop()
        self.page.save_chats()
        if error:
            self.caption, self.line, self.phase = "Не получилось", error, "stuck"

    # --- отвечаю -----------------------------------------------------------------------
    def on_voice(self, turn, path):
        if turn != self.turn or self.phase == "stuck":
            return
        if path.startswith("!"):  # голос не вышел: ответ остаётся текстом на экране
            self.voicing = False
            self.caption, self.phase = "Голос не получился: " + path[1:90], "stuck"
            return
        if not path:
            self.voicing = False
            return self.next_phrase()
        self.waiting.append(path)
        if self.player and self.playing() and self.queued is None:
            self.load_next()   # пока говорит прошлая фраза, эта уже готова к стыку
        if self.phase != "talk":
            self.phase = "talk"
            self.caption = "Спрашиваю · нажми на рой, чтобы ответить" \
                if self.page.persona.calling() else "Отвечаю · нажми на рой, чтобы перебить"
            self.next_phrase()

    def next_phrase(self):
        if self.player and self.playing():
            return
        if self.queued is not None or self.waiting:
            if self.queued is None:
                self.load_next()
            self.phase = "talk"
            self.player, self.queued = self.queued, None
            self.player.play()
            self.load_next()   # следующая фраза, если уже есть, ждёт во втором плеере
        elif not self.voicing and not self.writing:
            self.listen()

    def make_player(self):
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        player, output = QMediaPlayer(self), QAudioOutput(self)
        player.setAudioOutput(output)
        player.mediaStatusChanged.connect(lambda status, who=player: self.played(status, who))
        return player, output

    def load_next(self):
        """Следующую фразу кладём в свободный плеер заранее: стык без паузы."""
        if self.queued is not None or not self.waiting:
            return
        if self.players is None:
            self.players = [self.make_player(), self.make_player()]
            self.output = self.players[0][1]
        free = [one for one, _ in self.players if one is not self.player]
        spare = free[0] if free else self.players[0][0]
        spare.setSource(QUrl.fromLocalFile(self.waiting.pop(0)))
        self.queued = spare

    def halt_audio(self):
        self.waiting.clear()
        self.queued = None
        for one, _ in self.players or ():
            one.stop()

    def playing(self):
        return self.player.playbackState() == self.player.PlaybackState.PlayingState

    def played(self, status, who=None):
        if who is not self.player:   # статусы заготовленной фразы нам не нужны
            return
        if status in (self.player.MediaStatus.EndOfMedia, self.player.MediaStatus.InvalidMedia):
            self.player.stop()
            self.next_phrase()

    def interrupt(self):
        if self.phase in ("talk", "stuck"):
            self.turn += 1
            self.halt_audio()
            if self.writing and self.answer.strip():  # что успел сказать, остаётся в разговоре
                self.page.chat["messages"].append({"role": "assistant", "content": self.answer.strip(),
                                                   "thought": ""})
            self.writing = self.voicing = False
            self.listen()

    # --- окно --------------------------------------------------------------------------
    def eventFilter(self, watched, event):
        if watched is self.page.stack and event.type() == QEvent.Resize:
            self.setGeometry(watched.rect())
        return False

    def resizeEvent(self, _):
        self.dock.place()

    def mousePressEvent(self, event):
        if (event.position() - self.centre()).manhattanLength() < 260:
            self.interrupt()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.finish()
        elif event.key() == Qt.Key_Space:
            self.interrupt()
        else:
            super().keyPressEvent(event)

    def room(self):
        """(центр по высоте, радиус) роя: между именем сверху и панелью снизу."""
        top, bottom = 76, self.dock.y() - 62
        radius = max(40.0, min(190.0, self.width() * .28, (bottom - top) / 2 * .92))
        return (top + bottom) / 2, radius

    def centre(self):
        return QPointF(self.width() / 2, (self.ball or self.room())[0])

    def tick(self):
        if self.phase == "listen" and self.words and not self.muted \
                and time.monotonic() - self.heard_at > HUSH and self.ears.listening:
            self.phase, self.caption = "closing", "Думаю"
            self.ears.stop()
        now = time.monotonic()
        dt, self.last_tick = min(.1, now - self.last_tick), now
        if self.veil < 1:
            self.veil = min(1.0, self.veil + dt / .22)
        self.k = k = max(.5, dt / .016)   # 30 кадров вместо 60: шаги растягиваем на пропущенное время
        mix = lambda rate: 1 - (1 - rate) ** k
        goal = self.volume
        if self.phase == "talk":
            t = time.monotonic()
            goal = max(0.0, .45 + .35 * math.sin(t * 7) * math.sin(t * 2.3) + .2 * math.sin(t * 13))
        elif self.phase != "listen":
            goal = .04
        self.shown += (goal - self.shown) * mix(.18)
        thinking = self.phase in ("think", "closing")
        self.pondering += (float(thinking) - self.pondering) * mix(.08)
        self.spin += dt * (.45 + 1.05 * self.pondering + .4 * self.shown)
        high, radius = self.room()
        at, size = self.ball or (high, radius)
        self.ball = (at + (high - at) * mix(.18), size + (radius - size) * mix(.18))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(lens.outline(self))   # скруглённые углы окна не закрашиваем
        p.setOpacity(self.veil)
        lens.backdrop(p, self.rect())       # тот же фон, что у чата: не «другое окно»
        t = time.monotonic()
        centre = self.centre()
        radius = (self.ball or self.room())[1]
        thinking = self.phase in ("think", "closing")
        tone = QColor(T["fg"] if self.phase == "listen" else T["ac"])
        kind = self.page.persona.orb()
        if kind in orbs.DRAW:
            orbs.paint(kind, p, centre, radius * .92, t, self.spin, self.pondering,
                       0.0 if thinking else self.shown)
        p.setPen(Qt.NoPen)
        for i, dot in enumerate([] if kind in orbs.DRAW else self.dots):
            k = (i + .5) / DOTS
            phi, theta = math.acos(1 - 2 * k), 2.39996 * i + t * (1.7 if thinking else .35)
            swell = 0 if thinking else self.shown * (.34 * math.sin(dot[2] * 3 + t * 5) + .12)
            far = radius * (1 + swell)
            x, y, z = math.sin(phi) * math.cos(theta), math.cos(phi), math.sin(phi) * math.sin(theta)
            goal = (centre.x() + x * far, centre.y() + y * far)
            if dot[0] <= 1 and dot[1] <= 1:  # первый кадр: слетаются с краёв
                dot[0], dot[1] = dot[0] * self.width() + 2, dot[1] * self.height() + 2
            follow = 1 - (1 - .12) ** self.k
            dot[0] += (goal[0] - dot[0]) * follow
            dot[1] += (goal[1] - dot[1]) * follow
            tone.setAlphaF(.18 + .7 * (z + 1) / 2)
            p.setBrush(tone)
            size = (1.1 + 1.4 * (z + 1) / 2) * radius / 190
            p.drawEllipse(QPointF(dot[0], dot[1]), size, size)
        top = 18
        if self.dock.listed:  # кто сейчас на связи
            title = font(18, True)
            title.setFamily(DISPLAY)
            p.setFont(title)
            p.setPen(QColor(T["fg"]))
            item = self.page.persona.book.active
            p.drawText(QRectF(0, 14, self.width(), 28), Qt.AlignHCenter,
                       item["name"] if item else voices.name(self.page.voice_no))
            top = 44
        p.setPen(QColor(T["mu" if self.dock.listed else "fg"]))
        p.setFont(font(13 if self.dock.listed else 15, True))
        p.drawText(QRectF(0, top, self.width(), 24), Qt.AlignHCenter, self.caption)
        wide = min(460.0, self.width() - 48)
        if self.page.persona.calling():  # знакомство: сколько вопросов позади
            self.paint_meet(p, QRectF((self.width() - wide * .7) / 2, self.dock.y() - 82,
                                      wide * .7, 6))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(13, False))
        p.drawText(QRectF((self.width() - wide) / 2, self.dock.y() - 62, wide, 54),
                   Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap, self.line)

    def paint_meet(self, p, track):
        step, total = self.page.persona.meeting.step, len(self.page.persona.meeting.questions)
        p.setFont(font(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(track.translated(0, -18).adjusted(0, 0, 0, 10), Qt.AlignHCenter,
                   f"Знакомство · {step} из {total}")
        p.setPen(Qt.NoPen)
        track_tone = QColor(T["fg"])
        track_tone.setAlphaF(.12)
        p.setBrush(track_tone)
        p.drawRoundedRect(track, 3, 3)
        if step:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(track.x(), track.y(), max(6.0, track.width() * step / total),
                                     track.height()), 3, 3)
