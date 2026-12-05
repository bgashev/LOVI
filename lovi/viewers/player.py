"""LOVI Плеер: видео и звук. Крупный кадр, тихая панель, у звука — волна вместо пустоты."""
import json
import os
import threading
import time

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QKeySequence, QPainter, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QHBoxLayout, QMenu, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from ..editor import media
from ..editor.controls import IconButton
from ..parts import font
from ..playlist import clock
from ..store import data_dir
from ..toolparts import painter
from ..widgets import T, button, label, round_menu
from . import KINDS
from .base import ViewerWindow
from .eqpanel import EqPanel, Pipe

AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")
RATES = (.5, .75, 1.0, 1.25, 1.5, 2.0)
KEEP = 200  # стольким файлам помним место остановки


class Wave(QWidget):
    """Полоса перемотки: у звука с настоящей волной, у видео ровная."""
    seek = Signal(float)  # доля 0..1

    def __init__(self, tall=34):
        super().__init__()
        self.share, self.levels, self.hover = 0.0, [], None
        self.setFixedHeight(tall)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.length = 0.0
        self.setAccessibleName("Перемотка")

    def at(self, x):
        return max(0.0, min(1.0, (x - 8) / max(1, self.width() - 16)))

    def mousePressEvent(self, event):
        self.seek.emit(self.at(event.position().x()))

    def mouseMoveEvent(self, event):
        self.hover = self.at(event.position().x())
        if event.buttons() & Qt.LeftButton:
            self.seek.emit(self.hover)
        if self.length:
            self.setToolTip(clock(self.hover * self.length))
        self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        wide, middle = self.width() - 16, self.height() / 2
        done, rest = QColor(T["ac"]), QColor(T["line"])
        if self.levels:
            count = max(1, int(wide / 4))
            for i in range(count):
                a, b = i * len(self.levels) // count, (i + 1) * len(self.levels) // count
                level = max(self.levels[a:max(b, a + 1)] or [0])
                high = max(2.0, min(1.0, level) * (self.height() - 6))
                p.setBrush(done if i / count <= self.share else rest)
                p.drawRoundedRect(QRectF(8 + i * 4, middle - high / 2, 2.5, high), 1.2, 1.2)
        else:
            thick = 8 if self.hover is not None else 5
            p.setBrush(rest)
            p.drawRoundedRect(QRectF(8, middle - thick / 2, wide, thick), thick / 2, thick / 2)
            p.setBrush(done)
            p.drawRoundedRect(QRectF(8, middle - thick / 2, max(thick, wide * self.share), thick),
                              thick / 2, thick / 2)
        p.setBrush(done)
        p.drawEllipse(QRectF(8 + wide * self.share - 7, middle - 7, 14, 14))


class Record(QWidget):
    """Пока играет звук: пластинка, название и исполнитель."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.title, self.line, self.cover, self.angle = "", "", None, 0.0
        self.spin = QTimer(self)
        self.spin.setInterval(40)
        self.spin.timeout.connect(self.turn)

    def turn(self):
        self.angle = (self.angle + 1.6) % 360
        self.update()

    def mousePressEvent(self, _):
        self.clicked.emit()

    def paintEvent(self, _):
        p = painter(self)
        side = max(60.0, min(self.width() * .5, self.height() - 96))
        disc = QRectF(self.width() / 2 - side / 2, (self.height() - side - 70) / 2, side, side)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#17150F"))
        p.drawEllipse(disc)
        p.save()
        p.translate(disc.center())
        p.rotate(self.angle)
        p.setPen(QColor(255, 255, 255, 22))
        p.setBrush(Qt.NoBrush)
        for ring in range(5, 12):
            r = side / 2 * ring / 12
            p.drawEllipse(QRectF(-r, -r, r * 2, r * 2))
        r = side * .2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QRectF(-r, -r, r * 2, r * 2))
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(QRectF(-r * .12, -r * .72, r * .24, r * .24))
        p.drawEllipse(QRectF(-4, -4, 8, 8))
        p.restore()
        p.setPen(QColor(T["fg"]))
        p.setFont(font(17))
        text = p.fontMetrics().elidedText(self.title, Qt.ElideMiddle, self.width() - 60)
        p.drawText(QRectF(0, disc.bottom() + 18, self.width(), 26), Qt.AlignCenter, text)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(0, disc.bottom() + 46, self.width(), 20), Qt.AlignCenter, self.line)


class Screen(QVideoWidget):
    clicked = Signal()
    double = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def mouseDoubleClickEvent(self, _):
        self.double.emit()


class Viewer(ViewerWindow):
    kind = "player"
    waved = Signal(str, object)
    least = (640, 440)
    usual = (960, 640)

    def __init__(self, host=None):
        super().__init__(host)
        self.player, self.audio = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.places_file = os.path.join(str(data_dir()), "player.json")
        try:
            with open(self.places_file, encoding="utf-8") as file:
                self.memory = json.load(file)
            if not isinstance(self.memory, dict):
                raise ValueError
        except (OSError, ValueError):
            self.memory = {}
        self.audio.setVolume(float(self.memory.get("volume", .8)))
        self.loop, self.resume_at = False, 0
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.screen_, self.record = Screen(), Record()
        self.player.setVideoOutput(self.screen_)
        for item in (self.record, self.screen_):
            self.stack.addWidget(item)
        self.record.title = "Брось сюда видео или музыку"
        self.root.addWidget(self.stack, 1)

        self.panel = QWidget()
        box = QVBoxLayout(self.panel)
        box.setContentsMargins(14, 4, 14, 12)
        box.setSpacing(2)
        self.wave = Wave()
        self.wave.seek.connect(self.seek_share)
        box.addWidget(self.wave)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.time = label("0:00 / 0:00", "muted")
        self.time.setMinimumWidth(110)
        row.addWidget(self.time)
        row.addStretch()
        row.addWidget(IconButton("prev", "Предыдущий", "P", lambda: self.step(-1), still=True))
        self.play_button = IconButton("play", "Играть", "Пробел", self.toggle, round_=True)
        row.addWidget(self.play_button)
        row.addWidget(IconButton("next", "Следующий", "N", lambda: self.step(1), still=True))
        row.addStretch()
        self.rate_button = button("1×", "soft", self.rate_menu)
        self.rate_button.setStyleSheet("min-height: 32px; max-height: 32px; border-radius: 16px; "
                                       "padding: 0 10px;")
        self.rate_button.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.rate_button)
        self.loop_button = IconButton("loop", "Повтор", "L", self.toggle_loop, still=True)
        self.loop_button.setCheckable(True)
        row.addWidget(self.loop_button)
        self.mute_button = IconButton("volume", "Звук", "M", self.toggle_mute, still=True)
        row.addWidget(self.mute_button)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(round(self.audio.volume() * 100))
        self.volume.setFixedWidth(90)
        self.volume.setFocusPolicy(Qt.NoFocus)
        self.volume.setAccessibleName("Громкость")
        self.volume.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {T['line']}; }}"
            f"QSlider::sub-page:horizontal {{ border-radius: 2px; background: {T['ac']}; }}"
            f"QSlider::handle:horizontal {{ width: 12px; margin: -4px 0; border-radius: 6px; "
            f"background: {T['ac']}; }}")
        self.volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        row.addWidget(self.volume)
        row.addWidget(IconButton("full", "Во весь экран", "F", self.toggle_full, still=True))
        box.addLayout(row)
        self.pipe = Pipe(self.player, self.audio)
        saved = self.memory.get("eq")
        self.eq = EqPanel(saved if isinstance(saved, list) and len(saved) == 7 and
                          all(isinstance(g, (int, float)) for g in saved) else (0,) * 7)
        self.eq.changed.connect(self.apply_eq)
        self.eq.hide()
        holder = QVBoxLayout()
        holder.setContentsMargins(14, 0, 14, 0)
        holder.addWidget(self.eq)
        self.root.addLayout(holder)
        self.root.addWidget(self.panel)
        self.volume.valueChanged.connect(lambda _: self.pipe.volume())
        self.action("eq", "Эквалайзер", "E", self.toggle_eq)
        self.action("camera", "Кадр в PNG", "C", self.snapshot)
        self.action("list", "Дорожки", "", self.tracks_menu)

        self.screen_.clicked.connect(self.toggle)
        self.record.clicked.connect(self.toggle)
        self.screen_.double.connect(self.toggle_full)
        self.player.positionChanged.connect(self.moved)
        self.player.durationChanged.connect(self.moved)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.mediaStatusChanged.connect(self.status)
        self.player.errorOccurred.connect(self.failed)
        self.player.metaDataChanged.connect(self.meta)
        self.waved.connect(self.got_wave)
        self.idle, self.pointer = time.monotonic(), None
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.hide_panel)
        for keys, slot in (("E", self.toggle_eq), ("Space", self.toggle), ("K", self.toggle),
                           ("Left", lambda: self.jump(-5)), ("Right", lambda: self.jump(5)),
                           ("J", lambda: self.jump(-10)), ("Shift+Right", lambda: self.jump(30)),
                           ("Shift+Left", lambda: self.jump(-30)),
                           ("Up", lambda: self.louder(5)), ("Down", lambda: self.louder(-5)),
                           ("M", self.toggle_mute), ("F", self.toggle_full),
                           ("L", self.toggle_loop), ("C", self.snapshot),
                           ("N", lambda: self.step(1)), ("P", lambda: self.step(-1)),
                           ("[", lambda: self.rate_step(-1)), ("]", lambda: self.rate_step(1)),
                           (",", lambda: self.frame(-1)), (".", lambda: self.frame(1))):
            QShortcut(QKeySequence(keys), self, activated=slot)

    # --- файл ---------------------------------------------------------------
    def load(self, path):
        self.remember()
        self.opened(path)
        sound = os.path.splitext(path)[1].lower() in AUDIO
        self.stack.setCurrentWidget(self.record if sound else self.screen_)
        self.record.title = os.path.splitext(os.path.basename(path))[0]
        self.record.line = ""
        self.wave.levels, self.wave.share = [], 0.0
        self.wave.setFixedHeight(64 if sound else 30)
        self.resume_at = self.memory.get("places", {}).get(path, 0)
        if self.pipe.eq.flat:
            self.pipe.stop()  # новый файл на ровном эквалайзере — обычным путём
        self.player.setSource(QUrl.fromLocalFile(path))
        self.pipe.clear()
        self.apply_eq(tuple(self.eq.gains))
        self.player.play()
        if sound:
            threading.Thread(target=self.make_wave, args=(path,), daemon=True).start()

    def make_wave(self, path):
        try:
            levels = media.peaks(path)
        except Exception:
            levels = []
        try:
            self.waved.emit(path, levels)
        except RuntimeError:
            pass

    def got_wave(self, path, levels):
        if path == self.path and levels:
            top = max(levels) or 1
            self.wave.levels = [v / top for v in levels]
            self.wave.update()

    def meta(self):
        data = self.player.metaData()
        title = data.stringValue(QMediaMetaData.Title)
        artist = data.stringValue(QMediaMetaData.ContributingArtist) \
            or data.stringValue(QMediaMetaData.AlbumArtist)
        if title:
            self.record.title = title
        self.record.line = artist or data.stringValue(QMediaMetaData.AlbumTitle)
        self.record.update()

    def status(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.resume_at:
            at, self.resume_at = self.resume_at, 0
            if at < self.player.duration() - 8000:
                self.player.setPosition(at)
                self.say(f"Продолжаю с {clock(at / 1000)}")
        if status == QMediaPlayer.EndOfMedia:
            self.memory.get("places", {}).pop(self.path, None)
            if self.loop:
                self.player.setPosition(0)
                self.player.play()
            elif self.stack.currentWidget() is self.record:
                files = self.siblings()
                if self.path in files and files.index(self.path) + 1 < len(files):
                    self.step(1)

    def failed(self, error, text):
        if error != QMediaPlayer.NoError:
            self.say("Не получается проиграть этот файл")

    def remember(self):
        """Где остановились: длинное видео откроется с того же места."""
        places = self.memory.setdefault("places", {})
        if self.path and self.player.duration() > 120000:
            at = self.player.position()
            places.pop(self.path, None)
            if 15000 < at < self.player.duration() - 15000:
                places[self.path] = at
        while len(places) > KEEP:
            places.pop(next(iter(places)))
        self.memory["volume"] = self.audio.volume()
        try:
            with open(self.places_file, "w", encoding="utf-8") as file:
                json.dump(self.memory, file, ensure_ascii=False)
        except OSError:
            pass

    # --- эквалайзер -------------------------------------------------------------
    def toggle_eq(self):
        self.eq.setVisible(not self.eq.isVisible())

    def apply_eq(self, gains):
        """Ровный эквалайзер или другая скорость — звук идёт обычным путём, без обработки."""
        self.pipe.eq.set(gains)
        self.memory["eq"] = list(gains)
        wanted = not self.pipe.eq.flat and abs(self.player.playbackRate() - 1) < .01
        self.eq.note = ""
        # уже идём через фильтр — на ровных ручках там и остаёмся: переключать пути
        # посреди движения ручки — это щелчки и паузы
        wanted = wanted or (self.pipe.on and abs(self.player.playbackRate() - 1) < .01)
        if not wanted:
            self.pipe.stop()
            if not self.pipe.eq.flat:
                self.eq.note = "Работает только на скорости 1×"
        elif not self.pipe.start():
            self.eq.note = "Звуковая карта не поддерживает эквалайзер"
        self.eq.update()

    # --- управление ------------------------------------------------------------
    def toggle(self):
        if not self.path:
            return self.browse()
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def state_changed(self, state):
        playing = state == QMediaPlayer.PlayingState
        if not playing:
            self.pipe.clear()
        self.play_button.icon_name = "pause" if playing else "play"
        self.play_button.update()
        self.record.spin.start() if playing else self.record.spin.stop()

    def moved(self, *_):
        length, at = self.player.duration(), self.player.position()
        self.wave.length = length / 1000
        self.wave.share = at / length if length else 0.0
        self.wave.update()
        self.time.setText(f"{clock(at / 1000)} / {clock(length / 1000)}")

    def seek_share(self, share):
        self.pipe.clear()
        self.player.setPosition(round(share * self.player.duration()))

    def jump(self, seconds):
        self.pipe.clear()
        at = self.player.position() + int(seconds * 1000)
        self.player.setPosition(max(0, min(self.player.duration(), at)))

    def frame(self, direction):
        self.player.pause()
        self.jump(direction / 30)

    def louder(self, by):
        self.audio.setMuted(False)
        self.volume.setValue(self.volume.value() + by)
        self.say(f"Громкость {self.volume.value()}%")

    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.pipe.volume()
        self.mute_button.icon_name = "mute" if self.audio.isMuted() else "volume"
        self.mute_button.update()

    def toggle_loop(self):
        self.loop = not self.loop
        self.loop_button.setChecked(self.loop)
        self.say("Повтор включён" if self.loop else "Повтор выключен")

    def set_rate(self, rate):
        self.player.setPlaybackRate(rate)
        self.rate_button.setText(f"{rate:g}×")
        self.apply_eq(tuple(self.eq.gains))

    def rate_step(self, by):
        now = min(range(len(RATES)), key=lambda i: abs(RATES[i] - self.player.playbackRate()))
        self.set_rate(RATES[max(0, min(len(RATES) - 1, now + by))])

    def menu_at(self, widget, entries):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(name): slot for name, slot in entries}
        chosen = menu.exec(QCursor.pos() if widget is None
                           else widget.mapToGlobal(widget.rect().topLeft()))
        if chosen:
            actions[chosen]()

    def rate_menu(self):
        self.menu_at(self.rate_button, [(f"{r:g}×", lambda r=r: self.set_rate(r)) for r in RATES])

    def tracks_menu(self):
        entries = []
        for i, track in enumerate(self.player.audioTracks()):
            name = track.stringValue(QMediaMetaData.Language) or str(i + 1)
            entries.append((f"Звук: {name}", lambda i=i: self.player.setActiveAudioTrack(i)))
        subs = self.player.subtitleTracks()
        for i, track in enumerate(subs):
            name = track.stringValue(QMediaMetaData.Language) or str(i + 1)
            entries.append((f"Субтитры: {name}",
                            lambda i=i: self.player.setActiveSubtitleTrack(i)))
        if subs:
            entries.append(("Субтитры выключить", lambda: self.player.setActiveSubtitleTrack(-1)))
        files = self.siblings()
        for path in files[:40]:
            mark = "▶ " if path == self.path else "    "
            entries.append((mark + os.path.basename(path)[:60], lambda p=path: self.load(p)))
        if entries:
            self.menu_at(None, entries)

    def snapshot(self):
        if self.stack.currentWidget() is not self.screen_:
            return self.say("Кадр можно снять только с видео")
        image = self.screen_.videoSink().videoFrame().toImage()
        if image.isNull():
            return self.say("Кадра пока нет")
        stem = os.path.splitext(self.path)[0] + " — кадр " + \
            clock(self.player.position() / 1000).replace(":", "-")
        target, n = stem + ".png", 2
        while os.path.exists(target):
            target, n = f"{stem} ({n}).png", n + 1
        self.say("Кадр сохранён рядом с видео" if image.save(target)
                 else "Не получилось сохранить кадр")

    # --- полный экран ------------------------------------------------------------
    def full_changed(self, full):
        super().full_changed(full)
        self.panel.setVisible(True)
        if full:
            self.eq.hide()
        self.unsetCursor()
        if full:
            self.idle = time.monotonic()
            self.watch.start(300)
        else:
            self.watch.stop()

    def hide_panel(self):
        """Во весь экран: мышь замерла — панель и курсор прячутся."""
        pointer = QCursor.pos()
        if pointer != self.pointer:
            self.pointer, self.idle = pointer, time.monotonic()
            self.panel.show()
            self.screen_.unsetCursor()
        elif time.monotonic() - self.idle > 2.5 and \
                self.player.playbackState() == QMediaPlayer.PlayingState:
            self.panel.hide()
            self.screen_.setCursor(Qt.BlankCursor)

    # --- «В LOVI» -----------------------------------------------------------------
    def lovi_entries(self):
        if self.stack.currentWidget() is self.record:
            first = [self.tool_entry("Обрезать звук", "audio"),
                     self.tool_entry("Анализ звука", "analysis")]
        else:
            first = [self.tool_entry("Быстрая обрезка", "video"),
                     self.tool_entry("Видеоредактор", "editor"),
                     self.tool_entry("Анализ звука", "analysis")]
        return [*first, self.tool_entry("Удалить голос", "voice"), None,
                self.tool_entry("Конвертировать", "convert"),
                self.tool_entry("Сжать", "compress")]

    def to_tool(self, key, path=None):
        self.player.pause()
        super().to_tool(key, path)

    def shutdown(self):
        self.remember()
        self.pipe.stop()
        self.player.stop()
        self.player.setSource(QUrl())  # отпустить файл: на Windows иначе не удалить
        self.path = None
        self.record.spin.stop()
        self.watch.stop()
