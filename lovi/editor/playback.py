"""Движок предпросмотра на Qt Multimedia.

Часы общие. Главная дорожка держит два проигрывателя: пока один играет, второй
заранее открывает следующий клип, поэтому на стыке нет чёрной вспышки. Если
соседние куски идут из одного файла подряд (обычный разрез), проигрыватель не
трогаем вовсе. Наложение и звук имеют по своему проигрывателю и догоняют часы."""
from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QTransform
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink

from . import colour, matte, extra, grade, shelfstore
from .model import CROP

AHEAD = 1.5     # за сколько секунд до стыка открывать следующий клип
DRIFT = .25     # насколько проигрывателю можно разойтись с часами
SEEK_GAP = 45   # мс: не чаще перематываем, пока тянут за головку


def cropped(image, clip):
    """Картинка без отрезанных краёв (уже повёрнутая и отражённая)."""
    if not clip.cropped:
        return image
    w, h = image.width(), image.height()
    return image.copy(round(w * clip.crop_l), round(h * clip.crop_t),
                      max(1, round(w * (1 - clip.crop_l - clip.crop_r))), max(1, round(h * (1 - clip.crop_t - clip.crop_b))))


class Deck(QObject):
    """Один проигрыватель и то, что на нём сейчас стоит."""
    changed = Signal()
    broken = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.player, self.audio = QMediaPlayer(self), QAudioOutput(self)
        self.sink = QVideoSink(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.frame)
        self.player.mediaStatusChanged.connect(self.ready)
        self.player.errorOccurred.connect(lambda *_: self.broken.emit(self.path))
        self.path, self.ident, self.image, self.wanted = "", None, QImage(), None
        self.rolling = False

    def frame(self, frame):
        image = frame.toImage()
        if not image.isNull():
            self.image = image
            self.changed.emit()

    def loaded(self):
        return self.player.mediaStatus() in (
            QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia, QMediaPlayer.BufferingMedia,
            QMediaPlayer.EndOfMedia, QMediaPlayer.StalledMedia)

    def ready(self, _):
        if self.loaded() and self.wanted is not None:
            second, self.wanted = self.wanted, None
            self.player.setPosition(round(second * 1000))
            self.player.play() if self.rolling else self.player.pause()

    def show(self, path, second, rolling):
        """Открыть файл (если ещё не открыт) и встать на нужную секунду."""
        self.rolling = rolling
        if path != self.path:
            # сначала отпускаем прежний файл: иначе Qt успевает доложить «загружено»
            # про старый, и перемотка уходит в никуда
            self.wanted = None
            if self.path:
                self.player.stop()
                self.player.setSource(QUrl())
            self.path, self.image, self.wanted = path, QImage(), second
            self.player.setSource(QUrl.fromLocalFile(path))
            return
        self.seek(second)
        self.roll(rolling)

    def seek(self, second):
        if not self.loaded():
            self.wanted = second
            return
        self.player.setPosition(round(second * 1000))

    def roll(self, rolling):
        self.rolling = rolling
        if not self.loaded() or not self.path:
            return
        playing = self.player.playbackState() == QMediaPlayer.PlayingState
        if rolling and not playing:
            self.player.play()
        elif not rolling and self.player.playbackState() != QMediaPlayer.PausedState:
            self.player.pause()

    def position(self):
        return self.player.position() / 1000

    def drop(self):
        """Отпустить файл: на Windows открытый ролик нельзя удалить или переименовать."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.path, self.ident, self.image, self.wanted = "", None, QImage(), None


class Engine(QObject):
    hush = False        # пока пишут голос, ролик играет молча

    moved = Signal(float)   # где головка
    state = Signal(bool)    # играет или стоит
    redraw = Signal()
    broken = Signal(str)

    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.t, self.playing, self.rate = 0.0, False, 1.0
        self.proxies = extra.Proxies(shelfstore.cache(), self)
        self.proxies.ready.connect(self.refresh)
        self.decks = {name: Deck(self) for name in ("main", "next", "over", "over2", "sound", "sound2")}
        for deck in self.decks.values():
            deck.changed.connect(self.came)
            deck.broken.connect(self.broken)
        self.shown = -1                                           # какой кадр проекта сейчас на экране
        self.stills, self.tinted, self.passed = {}, {}, None      # картинки; перекрашенные кадры; последний кадр прошлого клипа
        self.clock, self.since_seek = QElapsedTimer(), QElapsedTimer()
        self.since_seek.start()
        self.base = 0.0
        self.pending = False
        self.timer = QTimer(self)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.tick)

    # --- управление ----------------------------------------------------------
    def play(self, rate=1.0):
        total = self.project.duration()
        if not total:
            return
        if self.t >= total - 1 / self.project.fps:
            self.t = 0.0
        self.rate, self.playing, self.base = rate, True, self.t
        self.clock.start()
        self.timer.start()
        self.sync(seek=True)
        self.state.emit(True)

    def pause(self):
        if not self.playing:
            return
        self.playing = False
        self.t = self.project.q(self.t)
        self.sync(seek=True)
        self.state.emit(False)
        self.moved.emit(self.t)

    def toggle(self):
        self.pause() if self.playing else self.play()

    def seek(self, t):
        self.t = self.project.q(min(max(t, 0.0), self.project.duration()))
        if self.playing:
            self.base = self.t
            self.clock.restart()
        self.pending = True
        self.timer.start()
        self.moved.emit(self.t)
        self.redraw.emit()

    def refresh(self):
        """Проект изменился: пересмотреть, что должно быть на экране."""
        self.t = min(self.t, self.project.duration())
        for deck in self.decks.values():
            deck.ident = None
        if self.playing:
            self.base = self.t
            self.clock.restart()
        self.sync(seek=True)
        self.redraw.emit()

    def close(self):
        self.proxies.close()
        self.timer.stop()
        self.playing = False
        for deck in self.decks.values():
            deck.drop()
        self.stills.clear()
        self.tinted.clear()

    # --- ход ------------------------------------------------------------------
    def came(self):
        """Пришёл кадр из файла. Пока играем, кадр на экране меняется с частотой проекта, а не файла."""
        if not self.playing:
            self.redraw.emit()

    def tick(self):
        if self.playing:
            self.t = self.base + self.clock.elapsed() / 1000 * self.rate
            total = self.project.duration()
            if self.t >= total:
                self.t = total
                self.pause()
                return
            self.follow()
            self.sync()
            self.moved.emit(self.t)
            frame = int(self.t * self.project.fps + 1e-6)
            if frame != self.shown:
                self.shown = frame
                self.redraw.emit()
        elif self.pending:
            if self.since_seek.elapsed() >= SEEK_GAP:
                self.pending = False
                self.since_seek.restart()
                self.sync(seek=True)
                self.redraw.emit()
        else:
            self.timer.stop()

    def follow(self):
        """Часы подравниваются под главный клип: так не приходится дёргать его перемоткой."""
        deck = self.decks["main"]
        clip = self.project.at("main", self.t)
        if (not clip or clip.kind != "video" or deck.ident != clip.id or self.rate != 1.0
                or deck.player.playbackState() != QMediaPlayer.PlayingState):
            return
        real = clip.start + (deck.position() - clip.src) / clip.speed
        gap = real - self.t
        if clip.covers(real) and abs(gap) < DRIFT:
            self.base += gap * .1
            self.t += gap * .1

    def sync(self, seek=False):
        for track in ("main", "over", "over2", "sound", "sound2"):
            self._track(track, seek)
        self._prepare()

    def _track(self, track, seek):
        deck = self.decks[track]
        clip = self.project.at(track, self.t)
        if not clip and track == "main" and self.t and not self.playing:
            last = self.project.at(track, self.t - 1 / self.project.fps)  # в самом конце держим кадр
            clip = last if last and self.t >= self.project.duration() - 1 / self.project.fps else None
        if not clip or clip.still:
            deck.ident = None
            deck.roll(False)
            return
        second = clip.source_at(self.t)
        path = self.proxies.source(clip)
        if deck.ident != clip.id:
            standby = self.decks["next"]
            continues = (self.playing and not seek and deck.path == path
                         and abs(deck.position() - second) < DRIFT)
            if track == "main" and clip.join and not deck.image.isNull():
                self.passed = clip.id, deck.image                    # под переходом виден последний кадр прошлого
            if track == "main" and not continues and standby.ident == clip.id:
                deck.roll(False)
                self.decks["main"], self.decks["next"] = standby, deck
                deck.ident = None
                deck = standby
                deck.roll(self.playing)
            elif not continues:
                deck.show(path, second, self.playing)
            deck.ident = clip.id
        elif seek:
            deck.show(path, second, self.playing)
        elif self.playing and deck.loaded() \
                and abs(deck.position() - second) > DRIFT * self.rate * max(1.0, clip.speed):
            if self.since_seek.elapsed() > 500:
                self.since_seek.restart()
                deck.seek(second)
        deck.roll(self.playing)
        deck.player.setPlaybackRate(self.rate * clip.speed)
        level = clip.level(self.t)
        if clip.fade_in:
            level *= min(1.0, (self.t - clip.start) / clip.fade_in)
        if clip.fade_out:
            level *= min(1.0, (clip.end - self.t) / clip.fade_out)
        if self.project.flag(clip.track, "mute") or self.hush:
            level = 0.0
        deck.audio.setVolume(min(1.0, max(0.0, level)))  # громче 100% слышно только в файле

    def _prepare(self):
        clip = self.project.at("main", self.t)
        horizon = clip.end if clip else self.t
        ahead = next((c for c in self.project.on("main") if c.start >= horizon - 1e-6), None)
        if not ahead or ahead.kind != "video" or ahead.start - self.t > AHEAD:
            return
        if clip and clip.path == ahead.path and clip.speed == ahead.speed \
                and abs(clip.src + clip.dur * clip.speed - ahead.src) < 2 / self.project.fps \
                and abs(clip.end - ahead.start) < 1e-6:
            return  # это просто разрез: играем дальше тем же проигрывателем
        standby = self.decks["next"]
        if standby.ident != ahead.id:
            standby.ident = ahead.id
            standby.show(self.proxies.source(ahead), ahead.src, False)

    # --- что рисовать -----------------------------------------------------------
    def picture(self, clip):
        if clip.still:
            image = self.stills.get(clip.path)
            if image is None:
                image = self.stills[clip.path] = QImage(clip.path)
            return image
        deck = self.decks[clip.track]
        return deck.image if deck.ident == clip.id or deck.path == self.proxies.source(clip) else QImage()

    def ready(self, clip, side):
        """Картинка клипа для окна: повёрнута, ужата до side точек и в своих красках. Один кадр считаем один раз."""
        image = self.picture(clip)
        if image.isNull():
            return image
        key = image.cacheKey(), clip.rotate, clip.mirror, clip.bright, clip.contrast, clip.sat, clip.warm, grade.key(clip.grade), side, *(getattr(clip, n) for n in CROP), str(clip.key), str(clip.mask)
        kept = self.tinted.get((clip.id, side))
        if kept and kept[0] == key:
            return kept[1]
        if (clip.tinted or matte.active(clip)) and max(image.width(), image.height()) > side:
            image = image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if clip.rotate:
            image = image.transformed(QTransform().rotate(clip.rotate))
        if clip.mirror:
            image = image.mirrored(True, False)
        image = matte.apply(colour.apply(cropped(image, clip), clip), clip)
        if len(self.tinted) > 48:
            self.tinted.clear()
        self.tinted[clip.id, side] = key, image
        return image
