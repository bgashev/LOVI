"""Детали «LOVI AI»: список моделей, ответ «из тумана», «проявка» картинки, голос."""
import time
import wave

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..widgets import T
from . import lens, dots

FOG = .45  # с: за столько слово всплывает на место


def smooth(value):
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def units(text):
    """Длина в единицах документа Qt (UTF-16)."""
    return len(text.encode("utf-16-le")) // 2


def pictured(word):
    """Есть ли в слове эмодзи или пиктограмма: их рисует цветной шрифт, контур ему не годится."""
    return any(ord(c) > 0xFFFF or 0x2190 <= ord(c) <= 0x2BFF or ord(c) in (0xFE0F, 0x200D)
               for c in word)


class Fog:
    """Новые слова ответа всплывают: поднимаются на четверть строки и снимают лёгкое размытие
    («B · Всплытие слов»). В документе слово прозрачное, пока летит, а рисует его paint() поверх."""

    def __init__(self, view):
        self.view = view
        self.seen = 0
        self.words = []  # (начало, конец, когда)
        view.fog = self
        self.clock = QTimer(view)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)

    def reveal(self, now=None):
        """Вызывать после каждой новой порции текста."""
        now = time.monotonic() if now is None else now
        plain = self.view.document().toPlainText()
        start = min(self.seen, len(plain))
        # позиции документа считаются в UTF-16: эмодзи там два знака, а в строке Python один
        at, delay = units(plain[:start]), 0.0
        fresh = plain[start:]
        gap = min(.05, .6 / max(1, fresh.count(" ") + fresh.count("\n")))
        for line in fresh.split("\n"):
            for word in line.split(" "):
                size = units(word)
                if word.strip() and not pictured(word):   # эмодзи цветные: им хватает проявления
                    self.words.append((at, at + size, now + delay))
                    delay += gap
                at += size + 1
        self.seen = len(plain)
        self.apply(now)
        if self.words:
            self.clock.start()

    def step(self):
        self.apply(time.monotonic())

    def ink(self, alpha):
        colour = QColor(T[self.view.color])
        colour.setAlphaF(alpha)
        look = QTextCharFormat()
        look.setForeground(QBrush(colour))
        look.setTextOutline(QPen(Qt.NoPen))
        return look

    def mark(self, start, stop, look):
        document = self.view.document()
        end = document.characterCount() - 1
        cursor = QTextCursor(document)
        cursor.setPosition(min(start, end))
        cursor.setPosition(min(stop, end), QTextCursor.KeepAnchor)
        cursor.mergeCharFormat(look)

    def apply(self, now):
        keep, hidden, shown = [], self.ink(0.0), self.ink(1.0)
        for start, stop, born in self.words:
            if (now - born) / FOG >= 1:
                self.mark(start, stop, shown)
            else:
                self.mark(start, stop, hidden)
                keep.append((start, stop, born))
        self.words = keep
        self.view.viewport().update()
        if not keep:
            self.clock.stop()

    def paint(self, p):
        """Летящие слова: сами рисуем их поверх документа."""
        if not self.words:
            return
        now = time.monotonic()
        document = self.view.document()
        layout = document.documentLayout()
        base = QColor(T[self.view.color])
        last = document.characterCount() - 1
        for start, stop, born in self.words:
            share = smooth((now - born) / FOG)
            if share <= 0 or start >= last:
                continue
            block = document.findBlock(start)
            lines = block.layout()
            if not block.isValid() or lines is None:
                continue
            inside = start - block.position()
            line = lines.lineForTextPosition(inside)
            if not line.isValid():
                continue
            box = layout.blockBoundingRect(block)
            cursor = QTextCursor(document)
            cursor.setPosition(min(stop, last))
            cursor.setPosition(min(start, last), QTextCursor.KeepAnchor)
            word = cursor.selectedText()
            probe = QTextCursor(document)
            probe.setPosition(min(start + 1, last))
            p.setFont(probe.charFormat().font())
            x = box.left() + line.cursorToX(inside)[0]
            y = box.top() + line.y() + line.ascent() + (1 - share) * line.height() * .25
            soft = 2.2 * (1 - share)
            if soft > .2:   # размытие: несколько бледных копий вокруг, сходятся к слову
                haze = QColor(base)
                haze.setAlphaF(.2 * share)
                p.setPen(haze)
                for dx, dy in ((-soft, 0), (soft, 0), (0, -soft), (0, soft)):
                    p.drawText(QPointF(x + dx, y + dy), word)
            ink = QColor(base)
            ink.setAlphaF(share * (1 - .35 * min(1.0, soft / 2.2)))
            p.setPen(ink)
            p.drawText(QPointF(x, y), word)


class Develop(QWidget):
    """Пока картинка, видео или звук готовятся — сетка точек; готовое проступает сквозь неё."""

    def __init__(self, wide, high, caption="Собираю свет"):
        super().__init__()
        self.setFixedSize(wide, high)
        self.caption = self.base = caption
        self.adapting = False   # идёт переписывание промта: подпись «дышит» точками
        self.corner = 16  # половина стороны — кадр круглый
        self.share = self.aim = 0.0
        self.picture = QImage()    # черновик от движка или готовая картинка
        self.done_at = None
        self.path = ""
        self.stamp = 0.0
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)

    def start(self):
        self.stamp = time.monotonic()
        self.clock.start()

    def progress(self, share):
        self.aim = max(self.aim, share)

    def preview(self, image):
        if not image.isNull():
            self.picture = image
            self.update()

    def finish(self, image, animate=True):
        self.picture = image
        self.aim = self.share = 1.0
        self.done_at = time.monotonic() - (0 if animate else 10)
        if animate:
            self.clock.start()
        self.update()

    def step(self):
        now = time.monotonic()
        passed, self.stamp = min(.1, now - (self.stamp or now)), now
        if self.done_at is None:  # между шагами движка облака всё равно плывут
            self.aim = min(.9, self.aim + passed * .004)
        self.share += (self.aim - self.share) * min(1.0, passed * 2.5)
        if self.done_at is not None and now - self.done_at > 1.6:
            self.clock.stop()
        self.update()

    def source(self):
        return self.picture.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                   Qt.SmoothTransformation)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), self.corner, self.corner)
        p.setClipPath(clip)
        since = None if self.done_at is None else time.monotonic() - self.done_at
        if since is None or since < .9:
            now = time.monotonic()
            shown = self.caption + "." * (int(now * 2.5) % 4) if self.adapting else self.caption
            dots.paint(p, QRectF(self.rect()), self.share, now - self.born, shown, self.corner)
            if since is None and not self.picture.isNull():  # черновик едва проступает
                p.setOpacity(.38 * smooth((self.share - .45) / .45))
                p.drawImage(0, 0, self.source())
                p.setOpacity(1)
        if since is not None and not self.picture.isNull():
            p.setOpacity(smooth(since / .9))
            p.drawImage(0, 0, self.source())
            p.setOpacity(1)
            sweep = (since - .6) / .9
            if 0 < sweep < 1:
                x = -160 + sweep * (self.width() + 320)
                light = QLinearGradient(x - 80, 0, x + 80, 60)
                for at, alpha in ((0, 0), (.5, 110), (1, 0)):
                    light.setColorAt(at, QColor(255, 244, 225, alpha))
                p.fillRect(self.rect(), light)

    def mousePressEvent(self, _):
        if self.path:
            from .. import viewers
            if not viewers.show_here(self, self.path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))


def peaks(path, count=48):
    """Высоты столбиков волны по WAV-файлу."""
    with wave.open(path, "rb") as sound:
        data = np.frombuffer(sound.readframes(sound.getnframes()), "<i2")
        seconds = sound.getnframes() / sound.getframerate()
    if not len(data):
        return [0.0] * count, 0.0
    parts = np.array_split(np.abs(data.astype(np.float32)), count)
    values = np.array([part.max() if len(part) else 0 for part in parts])
    return list(values / max(1.0, values.max())), seconds


class Wave(QWidget):
    def __init__(self, path):
        super().__init__()
        try:
            self.values, self.seconds = peaks(path)
        except (OSError, wave.Error):
            self.values, self.seconds = [0.0] * 48, 0.0
        self.share = 0.0
        self.setFixedSize(48 * 5, 34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i, value in enumerate(self.values):
            high = max(3.0, value * 30)
            p.setBrush(QColor(T["ac"] if i / len(self.values) <= self.share else T["mu"]))
            p.drawRoundedRect(QRectF(i * 5, 17 - high / 2, 3, high), 1.5, 1.5)


class Voice(QWidget):
    """Озвучка в разговоре: играть, волна, открыть папку."""

    def __init__(self, path):
        super().__init__()
        self.path, self.player = path, None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.play = lens.Round("play", "Слушать", self.toggle, 34, "go")
        self.wave = Wave(path)
        row.addWidget(self.play)
        row.addWidget(self.wave)
        row.addWidget(QLabel(f"{int(self.wave.seconds) // 60}:{int(self.wave.seconds) % 60:02d}"))
        row.addStretch()

    def make(self):
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.setSource(QUrl.fromLocalFile(self.path))
        self.player.positionChanged.connect(self.moved)
        self.player.playbackStateChanged.connect(self.state)

    def toggle(self):
        if not self.player:
            self.make()
        if self.player.isPlaying():
            self.player.pause()
        else:
            self.player.play()

    def moved(self, position):
        self.wave.share = position / max(1, self.player.duration())
        self.wave.update()

    def state(self, _):
        self.play.set("pause" if self.player.isPlaying() else "play")
