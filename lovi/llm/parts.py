"""Детали «LOVI AI»: список моделей, ответ «из тумана», «проявка» картинки, голос."""
import time
import wave

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QScrollArea,
                               QVBoxLayout, QWidget)

from ..widgets import T, button

KIND_TITLES = {"text": "Ум", "image": "Картинки", "video": "Видео", "voice": "Голос"}
WORKS = ("Текст", "Код", "Картинки", "Видео", "Голос")
FOG = .75  # с: за столько слово выходит из дымки


def smooth(value):
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


class Rating(QWidget):
    """Пять делений: насколько модель хороша в этом."""

    def __init__(self, value):
        super().__init__()
        self.value = value
        self.setFixedHeight(14)
        self.setMinimumWidth(90)
        self.setAccessibleName(f"{value} из 5")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        step = (self.width() + 4) / 5
        for i in range(5):
            p.setBrush(QColor(T["ac"] if i < self.value else T["line"]))
            p.drawRoundedRect(QRectF(i * step, 4, step - 4, 6), 3, 3)


class ModelPanel(QFrame):
    """Выпадающий список моделей с подробностями справа.

    rows(kind) → [dict(key, name, line, tag, license, facts, about, tip, works, rate)]
    state(key) → dict(have, partial, busy, share, caption, chosen, fit)"""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.kind, self.peek = page, "text", ""
        self.setObjectName("panel")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)
        self.items = QVBoxLayout()
        self.items.setContentsMargins(0, 0, 0, 0)
        self.items.setSpacing(2)
        self.items.setAlignment(Qt.AlignTop)
        row.addWidget(self.scroller(self.items, 216))
        self.info = QVBoxLayout()
        self.info.setContentsMargins(10, 6, 10, 6)
        self.info.setSpacing(8)
        self.info.setAlignment(Qt.AlignTop)
        row.addWidget(self.scroller(self.info), 1)
        self.buttons = {}
        self.bar = self.caption = self.main = None
        self.hide()

    def scroller(self, layout, width=0):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setLayout(layout)
        area.setWidget(holder)
        if width:
            area.setFixedWidth(width)
        return area

    def empty(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                self.empty(item.layout())

    def open_for(self, kind):
        rows = self.page.rows(kind)
        if kind != self.kind or not any(r["key"] == self.peek for r in rows):
            self.peek = self.page.chosen(kind) or (rows[0]["key"] if rows else "")
        self.kind = kind
        self.show()
        self.raise_()
        self.build()

    def look(self, key):
        self.peek = key
        self.build()

    def label(self, text, name="", wrap=True):
        item = QLabel(text)
        item.setObjectName(name)
        item.setWordWrap(wrap)
        self.info.addWidget(item)
        return item

    def chips(self, values):
        line = None
        for index, (text, on) in enumerate(values):
            if index % 3 == 0:
                line = QHBoxLayout()
                line.setSpacing(5)
                line.setAlignment(Qt.AlignLeft)
                self.info.addLayout(line)
            chip = QLabel(text)
            chip.setObjectName("fact" if on else "factoff")
            line.addWidget(chip)

    def build(self):
        rows = self.page.rows(self.kind)
        self.empty(self.items)
        self.empty(self.info)
        self.buttons = {}
        for row in rows:
            state = self.page.state(row["key"])
            mark = "  ✓" if state["have"] else ""
            item = button(f"{row['name']}{mark}\n{row['line']}",
                          "rowon" if row["key"] == self.peek else "row",
                          lambda key=row["key"]: self.look(key))
            item.setMinimumHeight(48)
            self.buttons[row["key"]] = item
            self.items.addWidget(item)
        if self.kind == "text":
            self.items.addWidget(button("Своя модель (.gguf)…", "", self.page.own_model))
        self.items.addWidget(button("Папка моделей…", "", self.page.choose_folder))
        row = next((r for r in rows if r["key"] == self.peek), None)
        self.bar = self.caption = self.main = None
        if not row:
            return
        state = self.page.state(row["key"])
        head = QHBoxLayout()
        name = QLabel(row["name"])
        name.setObjectName("head")
        name.setWordWrap(True)
        head.addWidget(name, 1)
        head.addWidget(button("✕", "", self.hide), 0, Qt.AlignTop)
        self.info.addLayout(head)
        self.label(f"{row['tag']} · {row['license']}", "muted")
        self.chips([(text, True) for text in row["facts"]])
        self.label(row["about"])
        self.label(row["tip"], "muted")
        self.chips([(w if w in row["works"] else f"{w}: нет", w in row["works"]) for w in WORKS])
        for title, value in row["rate"]:
            line = QHBoxLayout()
            word = QLabel(title)
            word.setFixedWidth(112)
            line.addWidget(word)
            line.addWidget(Rating(value), 1)
            self.info.addLayout(line)
        self.label("Оценки примерные, чтобы было проще выбрать.", "muted")
        if state["fit"]:
            self.label(state["fit"], "muted")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.info.addWidget(self.bar)
        self.caption = self.label("", "muted")
        actions = QHBoxLayout()
        self.main = button("", "go", lambda key=row["key"]: self.page.act(key))
        actions.addWidget(self.main, 1)
        if (state["have"] or state["partial"]) and not state["busy"]:
            actions.addWidget(button("Удалить", "soft",
                                     lambda key=row["key"]: self.page.remove_model(key)))
        self.info.addLayout(actions)
        self.sync()

    def sync(self):
        if not self.isVisible() or not self.main:
            return
        state = self.page.state(self.peek)
        self.bar.setVisible(state["busy"])
        self.bar.setValue(int(state["share"] * 1000))
        self.caption.setVisible(state["busy"])
        self.caption.setText(state["caption"])
        self.main.setText("Пауза" if state["busy"] else
                          "✓ Выбрана" if state["have"] and state["chosen"] else
                          "Выбрать" if state["have"] else
                          "Продолжить" if state["partial"] else "Скачать и выбрать")


class Fog:
    """Новые слова ответа выплывают из дымки. Работает поверх уже набранного документа."""

    def __init__(self, view):
        self.view = view
        self.seen = 0
        self.words = []  # (начало, конец, когда)
        self.clock = QTimer(view)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.step)

    def reveal(self, now=None):
        """Вызывать после каждой новой порции текста."""
        now = time.monotonic() if now is None else now
        plain = self.view.document().toPlainText()
        start = min(self.seen, len(plain))
        at, delay = start, 0.0
        for word in plain[start:].split(" "):
            if word:
                self.words.append((at, at + len(word), now + delay))
                delay += min(.05, .6 / max(1, plain[start:].count(" ")))
            at += len(word) + 1
        self.seen = len(plain)
        self.apply(now)
        if self.words:
            self.clock.start()

    def step(self):
        self.apply(time.monotonic())

    def apply(self, now):
        document = self.view.document()
        end = document.characterCount() - 1
        base = QColor(T[self.view.color])
        keep = []
        for start, stop, born in self.words:
            share = smooth((now - born) / FOG)
            ink, haze = QColor(base), QColor(base)
            ink.setAlphaF(share)
            haze.setAlphaF(.22 * (1 - share) * min(1.0, max(0.0, (now - born) * 8)))
            look = QTextCharFormat()
            look.setForeground(QBrush(ink))
            look.setTextOutline(QPen(haze, 5 * (1 - share)) if share < 1 else QPen(Qt.NoPen))
            cursor = QTextCursor(document)
            cursor.setPosition(min(start, end))
            cursor.setPosition(min(stop, end), QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(look)
            if share < 1:
                keep.append((start, stop, born))
        self.words = keep
        if not keep:
            self.clock.stop()


def _noise(wide=96, high=64, seed=7):
    """Плавный шум 0..1: по нему пятнами проступает изображение."""
    random = np.random.default_rng(seed)
    field = np.zeros((high, wide), np.float32)
    for cell, weight in ((26, .6), (11, .28), (5, .12)):
        grid = random.random((high // cell + 2, wide // cell + 2)).astype(np.float32)
        y, x = np.arange(high) / cell, np.arange(wide) / cell
        iy, ix = y.astype(int), x.astype(int)
        fy, fx = y - iy, x - ix
        fy, fx = (fy * fy * (3 - 2 * fy))[:, None], (fx * fx * (3 - 2 * fx))[None, :]
        top = grid[iy][:, ix] * (1 - fx) + grid[iy][:, ix + 1] * fx
        low = grid[iy + 1][:, ix] * (1 - fx) + grid[iy + 1][:, ix + 1] * fx
        field += weight * (top * (1 - fy) + low * fy)
    return (field - field.min()) / (field.max() - field.min())


class Develop(QWidget):
    """«Проявка»: из тёплой бумаги проступает тон, за ним цвет, потом резкость и блик."""

    def __init__(self, wide, high):
        super().__init__()
        self.setFixedSize(wide, high)
        self.field = _noise()
        self.share = self.aim = 0.0
        self.picture = QImage()    # черновик от движка или готовая картинка
        self.done_at = None
        self.path = ""
        self.stamp = 0.0
        self.grain = self.make_grain()
        self.placeholder = self.make_placeholder()
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.step)

    def make_grain(self):
        data = np.random.default_rng(3).integers(0, 255, (160, 160), np.uint8)
        return QImage(data.tobytes(), 160, 160, 160, QImage.Format_Grayscale8).copy()

    def make_placeholder(self):
        image = QImage(160, 120, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor("#5a4036"))
        p = QPainter(image)
        for x, y, r, color in ((105, 55, 80, "#ffc46b"), (40, 90, 90, "#8b3f6e"),
                               (60, 25, 70, "#ff7a4d"), (130, 105, 60, "#33204a")):
            glow = QRadialGradient(QPointF(x, y), r)
            glow.setColorAt(0, QColor(color))
            clear = QColor(color)
            clear.setAlpha(0)
            glow.setColorAt(1, clear)
            p.fillRect(image.rect(), glow)
        p.end()
        return image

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
        if self.done_at is None:  # между шагами движка картинка всё равно чуть дышит
            self.aim = min(.9, self.aim + passed * .004)
        self.share += (self.aim - self.share) * min(1.0, passed * 2.5)
        if self.done_at is not None and now - self.done_at > 1.6:
            self.clock.stop()
        self.update()

    def source(self, blur, tint=False):
        image = self.picture if not self.picture.isNull() else self.placeholder
        scaled = image.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        if blur > 1:
            scaled = scaled.scaled(max(2, int(scaled.width() / blur)),
                                   max(2, int(scaled.height() / blur)),
                                   Qt.IgnoreAspectRatio, Qt.SmoothTransformation) \
                .scaled(scaled.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        if tint:
            grey = scaled.convertToFormat(QImage.Format_Grayscale8) \
                .convertToFormat(QImage.Format_ARGB32_Premultiplied)
            p = QPainter(grey)
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            p.fillRect(grey.rect(), QColor("#e7bc8f"))
            p.end()
            return grey
        return scaled.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    def bloom(self, p, amount, image):
        if amount <= 0:
            return
        alpha = np.clip((amount * 1.3 - self.field) / .3, 0, 1)
        alpha = (alpha * alpha * (3 - 2 * alpha) * 255).astype(np.uint8)
        high, wide = alpha.shape
        pixels = np.zeros((high, wide, 4), np.uint8)
        pixels[..., 3] = alpha
        mask = QImage(pixels.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32_Premultiplied)
        layer = QImage(self.size(), QImage.Format_ARGB32_Premultiplied)
        layer.fill(Qt.transparent)
        q = QPainter(layer)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        q.drawImage(0, 0, image)
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.drawImage(self.rect(), mask)
        q.end()
        p.drawImage(0, 0, layer)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 16, 16)
        p.setClipPath(clip)
        since = None if self.done_at is None else time.monotonic() - self.done_at
        if since is None or since < .6:
            paper = QColor("#f3e7d6" if QColor(T["bg"]).lightness() > 128 else "#2b241f")
            p.fillRect(self.rect(), paper)
            sharp = smooth((self.share - .55) / .4)
            blur = 2 + (1 - sharp) * 12
            self.bloom(p, smooth(self.share / .46), self.source(max(8.0, blur), tint=True))
            self.bloom(p, smooth((self.share - .26) / .52), self.source(blur))
            p.setOpacity(.10 * (1 - sharp) + .03)
            p.setCompositionMode(QPainter.CompositionMode_Overlay)
            shift = int(time.monotonic() * 1000) % 160
            p.setBrushOrigin(shift, shift // 2)
            p.fillRect(self.rect(), QBrush(self.grain))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setOpacity(1)
        if since is not None and not self.picture.isNull():
            p.setOpacity(smooth(since / .6))
            p.drawImage(0, 0, self.source(1))
            p.setOpacity(1)
            sweep = (since - .5) / .9
            if 0 < sweep < 1:
                x = -160 + sweep * (self.width() + 320)
                light = QLinearGradient(x - 80, 0, x + 80, 60)
                for at, alpha in ((0, 0), (.5, 110), (1, 0)):
                    light.setColorAt(at, QColor(255, 244, 225, alpha))
                p.fillRect(self.rect(), light)

    def mousePressEvent(self, _):
        if self.path:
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
        self.play = button("▶", "go", self.toggle)
        self.play.setAccessibleName("Слушать")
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
        self.play.setText("❚❚" if self.player.isPlaying() else "▶")
