"""Умный режим «Строка»: молния в поле ссылки, настройки внутри него, прогресс в нём же."""
from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation,
                            Signal)
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QVBoxLayout,
                               QWidget)

from .nod import Nod
from .parts import font
from .widgets import T, Pill, animate

KINDS = [("video", "Видео"), ("audio", "Звук"), ("thumb", "Обложка")]
CHOICES = {
    "video": [("best", "Макс."), ("4320", "8K"), ("2160", "4K"), ("1080", "1080p"),
              ("720", "720p"), ("480", "480p"), ("360", "360p"), ("240", "240p"),
              ("144", "144p")],
    "audio": [("mp3-320", "MP3 320"), ("mp3", "MP3 V0"), ("orig", "Оригинал"),
              ("flac", "FLAC")],
    "thumb": [("thumb", "JPG"), ("thumb-png", "PNG"), ("thumb-webp", "WEBP"),
              ("thumb-orig", "Оригинал")],
}
DEFAULT = {"video": "best", "audio": "mp3-320", "thumb": "thumb"}
LOW, HIGH = 62, 196


def preset(settings):
    """(тип, качество, подпись) из настроек; всё непонятное заменяется обычным."""
    kind = settings.get("smart_type")
    if kind not in CHOICES:
        kind = "video"
    names = dict(CHOICES[kind])
    quality = settings.get(f"smart_{kind}")
    if quality not in names:
        quality = DEFAULT[kind]
    title = f"{dict(KINDS)[kind]} {names[quality]}"
    if quality == "thumb":
        title = "Обложка"
    return kind, quality, title


def bolt(cx, cy, size):
    """Молния с центром в точке."""
    points = ((13.5, 1), (4, 14), (11, 14), (9.5, 23), (20, 9.5), (13, 9.5))
    path = QPainterPath()
    for i, (x, y) in enumerate(points):
        spot = QPointF(cx + (x - 12) * size / 24, cy + (y - 12) * size / 24)
        path.lineTo(spot) if i else path.moveTo(spot)
    path.closeSubpath()
    return path


def halt(anim):
    """Останавливает анимацию, даже если она уже доиграла и удалена."""
    if anim:
        try:
            anim.stop()
        except RuntimeError:
            pass


class Bolt(QAbstractButton):
    """Включатель умного режима."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(46, 46)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Умный режим: скачивать сразу после вставки ссылки")
        self.setAccessibleName("Умный режим")
        self.heat = 0.0
        self.anim = None
        self.toggled.connect(self._run)
        self.setAttribute(Qt.WA_Hover)
        self.nod = Nod(self)

    def enterEvent(self, event):
        self.nod.start()
        super().enterEvent(event)

    def _run(self, on):
        halt(self.anim)
        self.anim = animate(self, float(self.heat), float(on), 600, self._heat,
                            QEasingCurve.OutBack)

    def _heat(self, value):
        self.heat = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = max(0.0, min(1.0, self.heat))

        def mixed(a, b):
            a, b = QColor(T[a]), QColor(T[b])
            return QColor.fromRgbF(*(x + (y - x) * k
                                     for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))

        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() or self.underMouse()
                 else Qt.NoPen)
        p.setBrush(mixed("soft", "ac"))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.translate(23, 23)
        p.rotate(180 * self.heat + self.nod.swing())
        p.setPen(Qt.NoPen)
        p.setBrush(mixed("mu", "on"))
        p.drawPath(bolt(0, 0, 22 * (1 + .1 * k)))


class Chips(QWidget):
    """Капсула вариантов с перетекающим ползунком."""
    picked = Signal(str)
    LIMIT = 480

    def __init__(self, thumb="ac", ink="on"):
        super().__init__()
        self.thumb, self.ink = thumb, ink
        self.options, self.index = [], 0
        self.x_ = self.w_ = 0.0
        self.anim = None
        self.alpha = 1.0
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def set(self, options, current):
        fresh = options != self.options
        self.options = list(options)
        self.index = [k for k, _ in options].index(current)
        metrics = QFontMetricsF(font(13))
        words = [metrics.horizontalAdvance(text) for _, text in options]
        room = self.LIMIT - 6 - 2 * len(words)
        pad = min(24 if len(options) > 5 else 30, max(8.0, (room - sum(words)) / len(words)))
        self.cells, x = [], 4.0
        for (_, text), word in zip(options, words):
            wide = word + pad
            self.cells.append((x, wide))
            x += wide + 2
        self.setFixedWidth(round(x + 2))
        self.setAccessibleDescription(options[self.index][1])
        goal_x, goal_w = self.cells[self.index]
        halt(self.anim)
        if fresh or not self.w_:
            self.x_, self.w_ = goal_x, goal_w
            return self.update()
        start_x, start_w = self.x_, self.w_

        def step(t):
            self.x_ = start_x + (goal_x - start_x) * t
            self.w_ = start_w + (goal_w - start_w) * t
            self.update()

        self.anim = animate(self, 0.0, 1.0, 480, step, QEasingCurve.OutBack)

    def choose(self, index):
        if 0 <= index < len(self.options) and index != self.index:
            self.picked.emit(self.options[index][0])

    def mousePressEvent(self, event):
        x = event.position().x()
        for i, (left, wide) in enumerate(self.cells):
            if left <= x <= left + wide:
                self.choose(i)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.choose(self.index + (1 if event.key() == Qt.Key_Right else -1))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.alpha)
        p.setPen(QPen(QColor(T["ac"]), 1.2) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 19.5, 19.5)
        if not self.options:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T[self.thumb]))
        p.drawRoundedRect(QRectF(self.x_, 4, self.w_, 32), 16, 16)
        p.setFont(font(13))
        for i, ((_, text), (left, wide)) in enumerate(zip(self.options, self.cells)):
            p.setPen(QColor(T[self.ink if i == self.index else "mu"]))
            p.drawText(QRectF(left, 4, wide, 32), Qt.AlignCenter, text)


class Levels(QWidget):
    """Качества барабаном: выбранное в капсуле по центру, соседи уходят в туман.
    Крутится колесом и стрелками, тянется мышью, по соседу можно кликнуть."""
    picked = Signal(str)
    STEP, WIDE, HIGH = 76, 300, 46

    def __init__(self):
        super().__init__()
        self.options, self.index = [], 0
        self.pos_, self.alpha = 0.0, 1.0
        self.anim, self.grab_at, self.turned = None, None, 0
        self.setFixedSize(self.WIDE, self.HIGH)
        self.setCursor(Qt.OpenHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def set(self, options, current):
        fresh = options != self.options
        self.options = list(options)
        self.index = [k for k, _ in options].index(current)
        self.setAccessibleName("Качество")
        self.setAccessibleDescription(options[self.index][1])
        if fresh:
            halt(self.anim)
            self.grab_at, self.pos_ = None, float(self.index)
            self.update()
        elif self.grab_at is None:
            self.glide()

    def glide(self):
        halt(self.anim)
        curve = QEasingCurve(QEasingCurve.OutBack)
        curve.setOvershoot(1.2)
        self.anim = animate(self, float(self.pos_), float(self.index), 360, self.step, curve)

    def step(self, value):
        self.pos_ = value
        self.update()

    def choose(self, index):
        index = min(max(index, 0), len(self.options) - 1)
        if index != self.index:
            self.picked.emit(self.options[index][0])

    def item_at(self, x):
        index = round(self.pos_ + (x - self.width() / 2) / self.STEP)
        return index if 0 <= index < len(self.options) else -1

    # --- мышь и клавиши ---------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return event.ignore()
        halt(self.anim)
        self.grab_at = (event.position().x(), self.pos_, False)
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.grab_at is None:
            return
        start, origin, moved = self.grab_at
        shift = event.position().x() - start
        self.grab_at = (start, origin, moved or abs(shift) > 5)
        self.step(min(max(origin - shift / self.STEP, -.3), len(self.options) - .7))

    def mouseReleaseEvent(self, event):
        if self.grab_at is None:
            return
        moved, self.grab_at = self.grab_at[2], None
        self.setCursor(Qt.OpenHandCursor)
        index = round(self.pos_) if moved else self.item_at(event.position().x())
        if index >= 0:
            self.choose(index)
        self.glide()

    def wheelEvent(self, event):
        delta = event.angleDelta()
        self.turned += delta.y() or delta.x()
        steps = int(self.turned / 120)  # тачпад копит мелкие доли щелчка
        if steps:
            self.turned -= steps * 120
            self.choose(self.index - steps)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.choose(self.index + (1 if event.key() == Qt.Key_Right else -1))
        else:
            super().keyPressEvent(event)

    # --- рисунок -----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.alpha)
        body = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        fog = QLinearGradient(body.left(), 0, body.right(), 0)
        solid, gone = QColor(T["soft"]), QColor(T["soft"])
        gone.setAlpha(0)
        for at, color in ((0, gone), (.22, solid), (.78, solid), (1, gone)):
            fog.setColorAt(at, color)
        p.setPen(Qt.NoPen)
        p.setBrush(fog)
        p.drawRoundedRect(body, 23, 23)
        if not self.options:
            return
        centre = body.center()
        p.setPen(QPen(QColor(T["fg"]), 1.4) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(centre.x() - 38, centre.y() - 19, 76, 38), 19, 19)
        half = self.width() / 2
        for i, (_, text) in enumerate(self.options):
            offset = i - self.pos_
            far = abs(offset)
            x = centre.x() + offset * self.STEP
            seen = max(0.0, 1 - far * .3) * min(max((half - abs(offset * self.STEP))
                                                    / (half * .44), 0.0), 1.0)
            if seen <= .01:
                continue
            near = far < .5
            grow = max(.7, 1 - far * .12)
            p.save()
            p.translate(x, centre.y())
            p.scale(grow, grow)
            p.setOpacity(self.alpha * (1.0 if near else seen))
            p.setFont(font(15 if near else 13))
            p.setPen(QColor(T["on" if near else "fg"]))
            p.drawText(QRectF(-45, -18, 90, 36), Qt.AlignCenter, text)
            p.restore()


class SmartField(Pill):
    """Поле ссылки: сверху молния, ввод и стрелка, ниже настройки умного режима."""
    changed = Signal(str, object)  # ключ настройки и значение
    resized = Signal(int)

    def __init__(self, entry, go):
        super().__init__(31)
        self.setFixedSize(500, LOW)
        self.settings = {}
        self.progress, self.done = 0.0, False
        self.anim = self.flow = None
        self.bolt = Bolt()
        self.bolt.setParent(self)
        self.bolt.move(8, 8)
        top = QWidget(self)
        top.setGeometry(62, 0, 438, LOW)
        row = QHBoxLayout(top)
        row.setContentsMargins(8, 8, 8, 8)
        row.addWidget(entry, 1)
        row.addWidget(go)

        self.body = QWidget(self)
        self.body.setGeometry(0, LOW, 500, HIGH - LOW)
        box = QVBoxLayout(self.body)
        box.setContentsMargins(8, 0, 8, 12)
        box.setSpacing(6)
        self.kinds, self.levels = Chips(), Levels()
        box.addWidget(self.kinds, 0, Qt.AlignHCenter)
        box.addWidget(self.levels, 0, Qt.AlignHCenter)
        from .widgets import label
        self.folder = label("", "muted")
        self.folder.setAlignment(Qt.AlignCenter)
        box.addWidget(self.folder)
        self.body.hide()
        self.open = False

        self.bolt.clicked.connect(lambda on: self.changed.emit("smart", on))
        self.kinds.picked.connect(lambda key: self.changed.emit("smart_type", key))
        self.levels.picked.connect(
            lambda key: self.changed.emit(f"smart_{preset(self.settings)[0]}", key))

    def show_preset(self, settings):
        self.settings = settings
        kind, quality, _ = preset(settings)
        self.bolt.setChecked(bool(settings.get("smart")))
        self.kinds.set(KINDS, kind)
        self.levels.set(CHOICES[kind], quality)
        folder = str(settings.get("folder", ""))
        short = QFontMetricsF(font(12, False)).elidedText(folder, Qt.ElideMiddle, 380)
        self.folder.setText("В папку " + short)

    def expand(self, on):
        """Поле плавно вырастает под настройки или сжимается обратно в строку."""
        if on == self.open:
            return
        self.open = on
        if on:
            self.body.show()
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.height()))
        self.anim.setEndValue(float(HIGH if on else LOW))
        self.anim.setDuration(560)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

        def step(h):
            self.setFixedHeight(round(h))
            k = max(0.0, min(1.0, (h - LOW) / (HIGH - LOW)))
            # без эффекта прозрачности: главный экран сам гаснет эффектом, вложенные ломают отрисовку
            for item in (self.kinds, self.levels):
                item.alpha = k * k
                item.update()
            self.folder.setVisible(k > .6)
            self.body.move(0, round(LOW - 14 * (1 - k)))
            self.resized.emit(round(h))

        def done():
            if not self.open:
                self.body.hide()

        self.anim.valueChanged.connect(step)
        self.anim.finished.connect(done)
        self.anim.start()

    def set_progress(self, value, done=False):
        self.done = done
        halt(self.flow)
        if value <= 0:
            self.progress = 0.0
            return self.update()
        self.flow = animate(self, float(self.progress), float(value), 300, self._flow)

    def _flow(self, value):
        self.progress = value
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.progress:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        shape = QPainterPath()
        radius = min(self.radius, rect.height() / 2)
        shape.addRoundedRect(rect, radius, radius)
        p.setClipPath(shape)
        color = QColor(T["ok" if self.done else "ac"])
        color.setAlpha(56)
        p.fillRect(QRectF(0, 0, self.width() * self.progress, self.height()), color)
