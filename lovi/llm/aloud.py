"""«Прочитать вслух»: ответ звучит по фразам прямо в разговоре, файлов не создаём."""
import re
import threading

from PySide6.QtCore import QObject, QUrl, Signal
from shiboken6 import isValid

from . import media, voices
from .call import clean
from .voicer import Voicer


def voice_key(page, text=""):
    """Каким голосом читать: выбранный, если скачан; казахский текст — только казахским."""
    ready = [m["key"] for m in media.VOICE
             if m.get("engine") != "clone" and page.models.path(m["key"])]
    if media.KAZAKH.search(text):
        return "issai" if "issai" in ready else ""
    others = [key for key in ready if key != "issai"] or ready
    picked = page.picked.get("voice")
    return picked if picked in others else others[0] if others else ""


def phrases(text):
    """Что читать: без разметки, кода и адресов."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    # таблицу читаем построчно: черту под шапкой пропускаем, ячейки — через запятую
    text = re.sub(r"(?m)^\s*\|[\s:|-]+\|\s*$\n?", "", text)
    text = re.sub(r"(?m)^\s*\|(.*)\|\s*$",
                  lambda row: ", ".join(c.strip() for c in row[1].split("|")) + ".", text)
    text = re.sub(r"[*_`|]+", "", text)  # иначе «**Да.** Дальше» не делится на фразы
    return [p for p in map(clean, media.sentences(text)) if p]


class Reader(QObject):
    made = Signal(int, str)   # номер прочтения, путь к WAV ("" — всё, "!…" — ошибка)

    def __init__(self, page, voicer=Voicer):
        super().__init__(page)
        self.page, self.make_voicer = page, voicer
        self.turn, self.button = 0, None
        self.waiting, self.more = [], False
        self.voicer = self.player = self.output = None
        self.made.connect(self.arrived)

    def toggle(self, text, button):
        """Нажатие значка: начать, а по тому же — замолчать."""
        same = button is self.button
        self.stop()
        if same:
            return
        lines = phrases(text)
        if not lines:
            return
        key = voice_key(self.page, text)
        if not key:
            self.page.status_line.setText(
                "Нужен казахский голос «Қазақша»." if media.KAZAKH.search(text)
                else "Сначала скачай голос.")
            return self.page.open_models("voice")
        self.button, self.more = button, True
        button.set("stop")
        turn, page = self.turn, self.page
        voicer = self.voicer = self.make_voicer(page.models.place(key), page.voice_no, page.speech)
        if key == "supertonic":
            lines = [voices.tone(voices.pronounce(x), page.emotion) for x in lines]

        def job():
            try:
                for line in lines:
                    if turn != self.turn:
                        return
                    path = voicer.say(line)
                    self.made.emit(turn, path)
                self.made.emit(turn, "")
            except Exception as error:
                self.made.emit(turn, "!" + str(error))

        threading.Thread(target=job, daemon=True).start()

    def arrived(self, turn, path):
        if turn != self.turn:
            return
        if path.startswith("!"):
            self.page.status_line.setText("Голос не получился: " + path[1:90])
            return self.stop()
        if path:
            self.waiting.append(path)
        else:
            self.more = False
        self.next()

    def next(self):
        if self.player and self.player.playbackState() == self.player.PlaybackState.PlayingState:
            return
        if self.waiting:
            if not self.player:
                from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
                self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
                self.player.setAudioOutput(self.output)
                self.player.mediaStatusChanged.connect(self.played)
            self.player.setSource(QUrl.fromLocalFile(self.waiting.pop(0)))
            self.player.play()
        elif not self.more:
            self.stop()

    def played(self, status):
        if status in (self.player.MediaStatus.EndOfMedia, self.player.MediaStatus.InvalidMedia):
            self.player.stop()
            self.next()

    def stop(self):
        self.turn += 1
        self.waiting, self.more = [], False
        if self.player:
            self.player.stop()
        if self.voicer:
            self.voicer.close()
            self.voicer = None
        button, self.button = self.button, None
        if button is not None and isValid(button):
            button.set("speaker")
