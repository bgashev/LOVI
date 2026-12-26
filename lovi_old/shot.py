"""Скриншот из буфера: карточка у трея с вариантами сохранения и весом каждого."""
import io
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from . import stats
from .clip import MAC, PAD
from .parts import font
from .widgets import T, animate

FORMATS = (("png", "PNG"), ("jpg", "JPG"), ("webp", "WebP"), ("pdf", "PDF"))
WIDE, HIGH = 360, 292
LIFE = 12.0  # секунд без мыши, после которых карточка уходит


def to_pil(image):
    """QImage из буфера в картинку Pillow; пустую прозрачность Windows выбрасываем."""
    from PIL import Image
    image = image.convertToFormat(QImage.Format_RGBA8888)
    picture = Image.frombytes("RGBA", (image.width(), image.height()), bytes(image.constBits()),
                              "raw", "RGBA", image.bytesPerLine())
    low, high = picture.getchannel("A").getextrema()
    return picture.convert("RGB") if low == 255 or high == 0 else picture


def encode(picture, kind):
    from PIL import Image
    out = io.BytesIO()
    if kind in ("jpg", "pdf") and picture.mode == "RGBA":
        white = Image.new("RGB", picture.size, "white")
        white.paste(picture, mask=picture.getchannel("A"))
        picture = white
    if kind == "png":
        picture.save(out, "PNG", optimize=False, compress_level=7)
    elif kind == "jpg":  # без прореживания цвета: тонкий текст остаётся чётким
        picture.save(out, "JPEG", quality=90, subsampling=0, optimize=True)
    elif kind == "webp":
        picture.save(out, "WEBP", quality=90, method=4)
    else:
        picture.save(out, "PDF", resolution=96, quality=92)
    return out.getvalue()


def weight(size):
    if size < 1024 * 1024:
        return f"{max(round(size / 1024), 1)} КБ"
    return f"{size / 1048576:.1f} МБ".replace(".", ",")


def free_path(folder, kind, moment=None):
    stem = f"Скриншот {(moment or datetime.now()):%Y-%m-%d %H.%M.%S}"
    path, n = Path(folder) / f"{stem}.{kind}", 2
    while path.exists():
        path, n = Path(folder) / f"{stem} ({n}).{kind}", n + 1
    return path


class ShotCard(QWidget):
    open_file = Signal(str)
    show_folder = Signal(str)
    compress = Signal(str)
    chosen = Signal(str)             # выбранный формат, чтобы запомнить
    encoded = Signal(int, str, object)

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.setAccessibleName("LOVI предлагает сохранить скриншот")
        self.setFixedSize(WIDE + 2 * PAD, HIGH + 2 * PAD)
        self.run, self.data, self.picture = 0, {}, None
        self.thumb, self.size_text = QPixmap(), ""
        self.kind, self.folder, self.saved, self.error = "png", "", "", ""
        self.hits, self.over, self.anim = {}, None, None
        self.shown, self.left, self.last, self.waiting = 0.0, LIFE, 0.0, None
        self.asking = False
        self.encoded.connect(self.on_encoded)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    # --- жизнь ---
    def offer(self, image, folder, kind):
        self.run += 1
        self.data, self.saved, self.error, self.waiting = {}, "", "", None
        self.kind = kind if kind in dict(FORMATS) else "png"
        self.folder, self.left = folder, LIFE
        self.size_text = f"{image.width()} × {image.height()}"
        self.thumb = QPixmap.fromImage(image.scaled(
            2 * (WIDE - 32), 2 * 116, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.picture = to_pil(image)
        run, picture = self.run, self.picture
        first = self.kind

        def work():
            for key in sorted((k for k, _ in FORMATS), key=lambda k: k != first):
                try:
                    result = encode(picture, key)
                except Exception:
                    result = None
                try:
                    self.encoded.emit(run, key, result)
                except RuntimeError:
                    return

        threading.Thread(target=work, daemon=True).start()
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = area.right() - self.width() + PAD - 14
        y = area.top() - PAD + 12 if MAC else area.bottom() - self.height() + PAD - 12
        self.move(x, y)
        self.show()
        self.raise_()

        def step(v):
            self.shown = v
            self.update()

        self.anim = animate(self, 0.0, 1.0, 420, step)
        self.last = time.monotonic()
        self.timer.start(50)

    def on_encoded(self, run, key, result):
        if run != self.run:
            return
        self.data[key] = result
        if self.waiting and key == self.kind:
            target, self.waiting = self.waiting, None
            self.write(target)
        self.update()

    def vanish(self):
        self.run += 1
        self.timer.stop()
        self.hide()
        self.picture, self.data = None, {}

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(now - self.last, .2), now
        if not self.underMouse() and not self.asking and not self.waiting:
            self.left -= passed
            if self.left <= 0:
                return self.vanish()
        self.update()

    # --- действия ---
    def pick(self, kind):
        self.kind, self.left, self.error = kind, LIFE, ""
        self.chosen.emit(kind)
        self.update()

    def save(self, path=None):
        target = path or free_path(self.folder, self.kind)
        if self.kind in self.data:
            self.write(target)
        else:
            self.waiting = target  # формат ещё кодируется: сохраним, как будет готов
            self.update()

    def write(self, target):
        content = self.data.get(self.kind)
        try:
            if content is None:
                raise OSError("не получилось сделать этот формат")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            Path(target).write_bytes(content)
        except OSError:
            self.error = "Не удалось сохранить. Выбери другую папку или формат"
        else:
            self.saved, self.error = str(target), ""
            stats.track("shot." + self.kind)
        self.left = LIFE
        self.update()

    def save_as(self):
        self.asking = True
        name = dict(FORMATS)[self.kind]
        path, _ = QFileDialog.getSaveFileName(
            None, "Сохранить скриншот", str(free_path(self.folder, self.kind)),
            f"{name} (*.{self.kind})")
        self.asking, self.left = False, LIFE
        if path:
            if not path.lower().endswith("." + self.kind):
                path += "." + self.kind
            self.save(path)

    def press(self, key):
        if key == "close":
            self.vanish()
        elif key in dict(FORMATS):
            self.pick(key)
        elif key == "save":
            self.save()
        elif key == "as":
            self.save_as()
        elif key in ("open", "folder", "compress"):
            signal = {"open": self.open_file, "folder": self.show_folder,
                      "compress": self.compress}[key]
            path = self.saved
            self.vanish()
            signal.emit(path)

    # --- мышь ---
    def hit(self, point):
        return next((k for k, box in self.hits.items() if box.contains(point)), None)

    def mouseMoveEvent(self, event):
        self.over = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press(self.hit(event.position()))

    # --- рисунок ---
    def pill(self, p, key, box, text, main=False, chosen=False):
        self.hits[key] = box
        over = self.over == key
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2" if over else "ac"] if main or chosen else
                          T["line" if over else "soft"]))
        p.drawRoundedRect(box, min(box.height() / 2, 18), min(box.height() / 2, 18))
        p.setFont(font(13))
        p.setPen(QColor(T["on" if main or chosen else "fg"]))
        p.drawText(box, Qt.AlignCenter, text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        k = self.shown
        p.setOpacity(k)
        p.translate(0, (1 - k) * (-18 if MAC else 18))
        card = QRectF(PAD, PAD, WIDE, HIGH)
        p.setPen(Qt.NoPen)
        for spread in (18, 12, 6):
            p.setBrush(QColor(0, 0, 0, 16))
            p.drawRoundedRect(card.adjusted(-spread, -spread + 6, spread, spread + 6),
                              24 + spread, 24 + spread)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 24, 24)
        self.hits = {}
        left, wide = card.left() + 16, WIDE - 32
        p.setFont(font(15))
        p.setPen(QColor(T["fg"]))
        title = "Сохранил" if self.saved else "Скриншот пойман"
        p.drawText(QRectF(left, card.top() + 12, wide, 24), Qt.AlignLeft | Qt.AlignVCenter, title)
        offset = QFontMetricsF(p.font()).horizontalAdvance(title) + 9
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        note = weight(len(self.data[self.kind])) if self.saved else self.size_text
        p.drawText(QRectF(left + offset, card.top() + 13, 160, 24),
                   Qt.AlignLeft | Qt.AlignVCenter, note)
        close = QRectF(card.right() - 40, card.top() + 10, 28, 28)
        self.pill(p, "close", close, "✕")
        frame = QRectF(left, card.top() + 48, wide, 116)
        clip = QPainterPath()
        clip.addRoundedRect(frame, 16, 16)
        p.setPen(Qt.NoPen)
        p.fillPath(clip, QColor(T["bg"]))
        if not self.thumb.isNull():
            size = self.thumb.size().scaled(frame.size().toSize(), Qt.KeepAspectRatio)
            spot = QRectF(0, 0, size.width(), size.height())
            spot.moveCenter(frame.center())
            p.save()
            p.setClipPath(clip)
            p.drawPixmap(spot, self.thumb, QRectF(self.thumb.rect()))
            p.restore()
        # полоска времени
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(int(left + 4), int(card.bottom() - 7),
                   int(left + 4 + (wide - 8) * max(self.left, 0) / LIFE), int(card.bottom() - 7))
        if self.saved:
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            name = QFontMetricsF(p.font()).elidedText(os.path.basename(self.saved),
                                                      Qt.ElideMiddle, wide)
            p.drawText(QRectF(left, card.top() + 178, wide, 22), Qt.AlignCenter, name)
            third = (wide - 16) / 3
            for i, (key, text) in enumerate((("open", "Открыть"), ("folder", "В папке"),
                                             ("compress", "Сжать"))):
                self.pill(p, key, QRectF(left + i * (third + 8), card.top() + 224, third, 40),
                          text, main=key == "open")
            return
        each = (wide - 18) / 4
        for i, (key, name) in enumerate(FORMATS):
            box = QRectF(left + i * (each + 6), card.top() + 174, each, 50)
            self.pill(p, key, box, "", chosen=key == self.kind)
            p.setFont(font(13))
            p.drawText(box.adjusted(0, 6, 0, -22), Qt.AlignCenter, name)
            size = self.data.get(key)
            p.setFont(font(11, False))
            p.setPen(QColor(T["on" if key == self.kind else "mu"]))
            p.drawText(box.adjusted(0, 26, 0, -4), Qt.AlignCenter,
                       weight(len(size)) if size else "…" if key not in self.data else "нет")
        main = QRectF(left, card.top() + 232, wide - 128, 40)
        self.pill(p, "save", main, "Сохраняю…" if self.waiting else "Сохранить", main=True)
        self.pill(p, "as", QRectF(main.right() + 8, main.top(), 120, 40), "Куда…")
        if self.error:
            p.setFont(font(11, False))
            p.setPen(QColor(T["bad"]))
            p.drawText(QRectF(left, card.top() + 272, wide, 14), Qt.AlignCenter, self.error)
