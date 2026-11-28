"""Умный режим «Строка»: молния в поле ссылки, настройки внутри него, прогресс в нём же."""
from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation,
                            Signal)
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QVBoxLayout,
                               QWidget)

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
        p.rotate(180 * self.heat)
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


class Levels(Chips):
    """Варианты качества. Длинный ряд свёрнут в капсулу и раскрывается гармошкой,
    как «Остров» внизу экрана; короткий ряд виден целиком."""
    FOLD = 5        # с какого числа вариантов ряд сворачивается
    CAPTION = "Качество"

    def __init__(self):
        super().__init__("fg", "bg")
        self.setMouseTracking(True)
        self.open, self.opened, self.over, self.cool = 0.0, False, -1, False
        self.motion = None
        self.closer = QTimer(self)
        self.closer.setSingleShot(True)
        self.closer.timeout.connect(lambda: self.set_open(False))

    def folds(self):
        return len(self.options) >= self.FOLD

    def set(self, options, current):
        fresh = options != self.options
        super().set(options, current)
        if fresh:
            self.reset()
        self.setCursor(Qt.ArrowCursor if self.folds() else Qt.PointingHandCursor)

    def reset(self):
        halt(self.motion)
        self.closer.stop()
        self.open, self.opened, self.over, self.cool = 0.0, False, -1, False
        self.update()

    def set_open(self, value):
        self.closer.stop()
        if value == self.opened:
            return
        self.opened = value
        if not value:
            self.over = -1
        halt(self.motion)
        curve = QEasingCurve(QEasingCurve.OutBack if value else QEasingCurve.OutCubic)
        if value:
            curve.setOvershoot(1.1)

        def step(v):
            self.open = v
            self.update()

        self.motion = animate(self, float(self.open), float(value), 520 if value else 380,
                              step, curve)

    # --- геометрия -------------------------------------------------------
    def rest_width(self):
        words = QFontMetricsF(font(13))
        pips = 14 + 5 * (len(self.options) - 1) + 4 * (len(self.options) - 1)
        return (18 + words.horizontalAdvance(self.CAPTION) + 7
                + words.horizontalAdvance(self.options[self.index][1]) + 13 + pips + 18)

    def shape(self):
        rest = self.rest_width()
        wide = min(rest + (self.width() - 1 - rest) * self.open, self.width() - 1.0)
        high = 36 + 3 * max(0.0, min(self.open, 1.0))
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def spread(self, centre):
        """Место пункта: из середины к своей ячейке."""
        middle = self.width() / 2
        return middle + (centre - middle) * self.open

    def index_at(self, point):
        if self.opened and self.open > .5 and self.shape().contains(point):
            for i, (left, wide) in enumerate(self.cells):
                if left - 1 <= point.x() <= left + wide + 1:
                    return i
        return -1

    # --- мышь и клавиши ---------------------------------------------------
    def mouseMoveEvent(self, event):
        if not self.folds():
            return
        inside = self.shape().adjusted(-4, -4, 4, 4).contains(event.position())
        if inside:
            self.closer.stop()
            if not self.cool:
                self.set_open(True)
        elif self.opened and not self.closer.isActive():
            self.closer.start(240)
        self.over = self.index_at(event.position())
        self.setCursor(Qt.PointingHandCursor if inside else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.cool, self.over = False, -1
        if self.opened:
            self.closer.start(240)
        self.update()

    def mousePressEvent(self, event):
        if not self.folds():
            return super().mousePressEvent(event)
        if event.button() != Qt.LeftButton or not self.shape().contains(event.position()):
            return event.ignore()
        index = self.index_at(event.position())
        if index < 0:
            self.cool = False
            return self.set_open(True)
        self.cool = True  # после выбора не раскрываться, пока не увели мышь
        self.choose(index)
        self.closer.start(300)

    def keyPressEvent(self, event):
        if self.folds():
            if event.key() in (Qt.Key_Left, Qt.Key_Right):
                self.set_open(True)
            elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                return self.set_open(not self.opened)
            elif event.key() == Qt.Key_Escape and self.opened:
                return self.set_open(False)
        super().keyPressEvent(event)

    def focusOutEvent(self, _):
        self.set_open(False)

    def hideEvent(self, _):
        self.reset()

    # --- рисунок -----------------------------------------------------------
    def paintEvent(self, event):
        if not self.folds():
            return super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)

        def ink(name, alpha):
            color = QColor(T[name])
            color.setAlphaF(max(0.0, min(alpha, 1.0)) * self.alpha)
            return color

        body = self.shape()
        p.setPen(QPen(ink("ac", 1), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(ink("fg", 1))
        p.drawRoundedRect(body, body.height() / 2, body.height() / 2)
        p.setFont(font(13))
        middle = self.height() / 2
        rest = max(0.0, min(1 - self.open * 2.5, 1.0))
        if rest > .01:
            words = QFontMetricsF(p.font())
            name = self.options[self.index][1]
            x = (self.width() - self.rest_width()) / 2 + 18
            for text, alpha in ((self.CAPTION, .55), (name, 1.0)):
                wide = words.horizontalAdvance(text)
                p.setPen(ink("bg", alpha * rest))
                p.drawText(QRectF(x, middle - 12, wide + 4, 24), Qt.AlignLeft | Qt.AlignVCenter,
                           text)
                x += wide + 7
            x += 6
            p.setPen(Qt.NoPen)
            for i in range(len(self.options)):
                wide = 14 if i == self.index else 5
                p.setBrush(ink("ac", rest) if i == self.index else ink("bg", .3 * rest))
                p.drawRoundedRect(QRectF(x, middle - 2.5, wide, 5), 2.5, 2.5)
                x += wide + 4
        shown = max(0.0, min((self.open - .25) / .6, 1.0))
        if shown <= .01:
            return
        clip = QPainterPath()
        clip.addRoundedRect(body, body.height() / 2, body.height() / 2)
        p.setClipPath(clip)
        scale = .6 + .4 * self.open
        p.setPen(Qt.NoPen)
        p.setBrush(ink("ac", shown))
        centre = self.spread(self.x_ + self.w_ / 2)
        p.drawRoundedRect(QRectF(centre - self.w_ * scale / 2, middle - 16 * scale,
                                 self.w_ * scale, 32 * scale), 16 * scale, 16 * scale)
        for i, ((_, text), (left, wide)) in enumerate(zip(self.options, self.cells)):
            centre = self.spread(left + wide / 2)
            cell = QRectF(centre - wide * scale / 2, middle - 16 * scale, wide * scale, 32 * scale)
            if i == self.over and i != self.index:
                p.setPen(Qt.NoPen)
                p.setBrush(ink("bg", .15 * shown))
                p.drawRoundedRect(cell, 16 * scale, 16 * scale)
            p.setPen(ink("on" if i == self.index else "bg", shown))
            p.drawText(cell.adjusted(-6, 0, 6, 0), Qt.AlignCenter, text)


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
