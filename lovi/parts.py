"""Элементы минималистичного экрана: фраза, плитка действия, большая кнопка, превью."""
import math
import time

from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation,
                            Signal)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QTextLayout, QTextOption
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import comet
from .typeface import display
from .widgets import FAMILIES, T, animate


def font(size, bold=True):
    item = QFont()
    item.setFamilies(FAMILIES)
    item.setHintingPreference(QFont.PreferNoHinting)      # подгонка под пиксели на Windows превращала «а» в «ә»
    item.setPixelSize(size)
    item.setWeight(QFont.Bold if bold else QFont.Normal)
    return item


class Phrase(QWidget):
    """Фраза, буквы которой по очереди всплывают снизу."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(54)
        self.old = self.text = ""
        self.t = 1.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(1100)
        self.anim.valueChanged.connect(self._step)

    def show_text(self, text):
        self.old, self.text = self.text, text
        self.anim.stop()
        self.t = 0.0
        self.anim.start()

    def _step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(display(25))
        metrics = QFontMetricsF(p.font())
        base = self.height() / 2 + metrics.ascent() / 2 - 3
        ease = QEasingCurve(QEasingCurve.OutBack)

        def draw(text, progress, leaving):
            x = (self.width() - metrics.horizontalAdvance(text)) / 2
            for i, char in enumerate(text):
                delay = i / max(len(text), 1) * .5
                v = min(max((progress - delay) / .5, 0.0), 1.0)
                color = QColor(T["fg"])
                color.setAlphaF(1 - v if leaving else v)
                p.setPen(color)
                shift = -18 * v if leaving else 22 * (1 - ease.valueForProgress(v))
                # позиция по ширине префикса сохраняет кернинг
                p.drawText(int(x + metrics.horizontalAdvance(text[:i])), int(base + shift), char)

        if self.t < .5 and self.old:
            draw(self.old, self.t * 2, True)
        draw(self.text, max(self.t * 1.5 - .5, 0.0) if self.old else self.t, False)


class ActButton(QAbstractButton):
    """Кнопка действия: сама же и жидкий прогресс-бар."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(56)
        self.setCursor(Qt.PointingHandCursor)
        self.mode, self.progress, self.shown = "ready", 0.0, 0.0
        self.appear = 1.0
        self.anim = None
        self.keyed = False  # рамка фокуса только для клавиатуры
        self.setAttribute(Qt.WA_Hover)
        self.spread, self.spreading = 0.0, None  # «Кивок»: буквы чуть расходятся
        self.phase, self.stage, self.detail, self.caption = "wait", "", "", None
        self.since = 0.0  # когда начался этап: фразы и секунды считаются отсюда
        self.pulse = QTimer(self)
        self.pulse.setTimerType(Qt.PreciseTimer)
        self.pulse.setInterval(16)  # ровные 60 кадров: на 33 мс свет шёл рывками
        self.pulse.timeout.connect(self.update)

    def run(self, progress, stage="", detail="", caption=None):
        """Загрузка идёт: этап выбирает движение света и подпись."""
        phase = comet.phase_of(progress, stage)
        if self.mode != "run" or phase != self.phase:
            self.since = time.monotonic()
        self.phase, self.stage, self.detail, self.caption = phase, stage, detail, caption
        self.set_state("run", "", progress or 0.0)

    def words(self):
        """(подпись, секунды этапа или "") во время загрузки."""
        passed = time.monotonic() - self.since
        if self.caption and self.phase != "merge":
            return self.caption, ""
        text = comet.status(self.phase, passed, self.shown, self.stage, self.detail)
        return text, "" if self.phase == "load" else comet.clock(passed)

    def text_now(self):
        if self.mode != "run":
            return self.text()
        return "Нажми, чтобы отменить" if self.underMouse() else self.words()[0]

    def spread_to(self, goal):
        if self.spreading:
            self.spreading.stop()
        self.spreading = QVariantAnimation(self)
        self.spreading.setStartValue(float(self.spread))
        self.spreading.setEndValue(float(goal))
        self.spreading.setDuration(300)
        self.spreading.setEasingCurve(QEasingCurve.OutCubic)
        self.spreading.valueChanged.connect(self._spread)
        self.spreading.start()

    def _spread(self, value):
        self.spread = value
        self.update()

    def enterEvent(self, event):
        self.spread_to(1)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.spread_to(0)
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def set_state(self, mode, text, progress=None):
        if mode != self.mode:
            self.shown = 0.0
        self.mode = mode
        if mode == "run":
            if not self.pulse.isActive():
                self.pulse.start()
            text = text or self.words()[0]
            self.setAccessibleName(f"{text}. Нажми, чтобы отменить")
        else:
            self.pulse.stop()
            self.setAccessibleName("")
        self.setText(text)
        if progress is not None:
            if self.anim:
                self.anim.stop()
            self.anim = QVariantAnimation(self)
            self.anim.setStartValue(float(self.shown))
            self.anim.setEndValue(float(progress))
            self.anim.setDuration(300)
            self.anim.valueChanged.connect(self._step)
            self.anim.start()
        self.update()

    def _step(self, value):
        self.shown = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(rect, 27, 27)
        fill = {"ready": T["ac"], "run": T["soft"], "done": T["ok"], "error": T["soft"]}[self.mode]
        if not self.isEnabled():
            fill = T["soft"]
        elif self.mode == "ready" and self.underMouse():
            fill = T["ac2"]
        p.fillPath(shape, QColor(fill))
        if self.mode == "run":
            p.setClipPath(shape)
            comet.paint(p, rect, time.monotonic(), self.phase, self.shown)
            p.setClipping(False)
        if (self.hasFocus() and self.keyed) or (
                self.mode != "ready" and self.underMouse() and self.isEnabled()):
            p.setPen(QPen(QColor(T["fg"]), 1.2))
            p.drawPath(shape)
        text = {"ready": T["on"], "run": T["fg"], "done": "#FFFFFF", "error": T["bad"]}[self.mode]
        p.setPen(QColor(text if self.isEnabled() else T["mu"]))
        p.setFont(font(16))
        p.setOpacity(self.appear)
        if self.mode == "run":
            return self.paint_words(p, rect)
        if self.mode == "ready" and self.isEnabled() and self.spread:
            face = p.font()
            face.setLetterSpacing(QFont.AbsoluteSpacing, .8 * self.spread)
            p.setFont(face)
        words = p.fontMetrics().elidedText(self.text(), Qt.ElideRight, int(rect.width()) - 32)
        p.drawText(rect.translated(0, 9 * (1 - self.appear)), Qt.AlignCenter, words)

    def paint_words(self, p, rect):
        """Фраза этапа мягко перелистывается, рядом тикают секунды."""
        if self.underMouse():
            p.drawText(rect, Qt.AlignCenter, "Нажми, чтобы отменить")
            return
        text, seconds = self.words()
        k = 1.0
        if seconds and not self.caption:
            k = min(((time.monotonic() - self.since) % comet.TURN) / .35, 1.0)
        k = 1 - (1 - k) ** 3
        metrics = QFontMetricsF(p.font())
        gap = 46 if seconds else 0
        text = metrics.elidedText(text, Qt.ElideRight, rect.width() - 40 - gap)
        wide = metrics.horizontalAdvance(text)
        x = rect.center().x() - (wide + gap) / 2
        base = rect.center().y() + (metrics.ascent() - metrics.descent()) / 2
        p.setOpacity(self.appear * k)
        p.drawText(QPointF(x, base + 10 * (1 - k)), text)
        if seconds:
            p.setOpacity(self.appear * .55)
            p.setFont(font(13, False))
            p.drawText(QPointF(x + wide + 12, base), seconds)


class Picture(QAbstractButton):
    """Превью с закруглёнными углами; для фото ещё и галочка выбора."""
    toggled_ = Signal()

    def __init__(self, width, height, caption="", selectable=False, index=0):
        super().__init__()
        self.setFixedSize(width, height)
        self.caption, self.index = caption, index
        self.pix = QPixmap()
        self.alpha = 0.0
        self.setCheckable(selectable)
        self.setChecked(selectable)
        if selectable:
            self.setCursor(Qt.PointingHandCursor)
            self.setAccessibleName(f"Файл {index}")
        else:
            self.setFocusPolicy(Qt.NoFocus)

    def load(self, data):
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self.pix = pix.scaled(self.size() * 2, Qt.KeepAspectRatioByExpanding,
                                  Qt.SmoothTransformation)
            animate(self, 0.0, 1.0, 500, self._fade)

    def _fade(self, value):
        self.alpha = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(rect, 17, 17)
        p.setClipPath(shape)
        if self.isCheckable() and not self.isChecked():
            p.setOpacity(.35)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        hue = (18 + self.index * 47) % 360
        gradient.setColorAt(0, QColor.fromHsl(hue, 150, 175))
        gradient.setColorAt(1, QColor.fromHsl((hue + 80) % 360, 110, 100))
        p.fillRect(rect, gradient)
        if not self.pix.isNull():
            keep = p.opacity()
            p.setOpacity(keep * self.alpha)
            side = self.pix.size()
            scale = max(rect.width() / side.width(), rect.height() / side.height())
            w, h = side.width() * scale, side.height() * scale
            p.drawPixmap(QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h),
                         self.pix, QRectF(self.pix.rect()))
            p.setOpacity(keep)
        if self.caption:
            p.setFont(font(11))
            width = p.fontMetrics().horizontalAdvance(self.caption) + 14
            chip = QRectF(rect.right() - width - 6, rect.bottom() - 25, width, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(chip, 9, 9)
            p.setPen(QColor("white"))
            p.drawText(chip, Qt.AlignCenter, self.caption)
        p.setOpacity(1)
        if self.isCheckable() and self.isChecked():
            dot = QRectF(rect.right() - 27, 7, 20, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(dot)
            p.setPen(QColor(T["on"]))
            p.setFont(font(12))
            p.drawText(dot, Qt.AlignCenter, "✓")
        if self.hasFocus():
            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawPath(shape)


class Title(QWidget):
    """Название поста: не больше трёх строк, лишнее уходит в многоточие."""
    LINES = 3

    def __init__(self, text):
        super().__init__()
        self.text = " ".join(text.split())
        self.rows = []
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setFixedHeight(24)

    def resizeEvent(self, _):
        face = font(18)
        metrics = QFontMetricsF(face)
        layout = QTextLayout(self.text, face)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        self.rows = []
        layout.beginLayout()
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(40, self.width()))
            start = line.textStart()
            if len(self.rows) == self.LINES - 1:
                rest = self.text.encode("utf-16-le")[start * 2:].decode("utf-16-le", "ignore")
                self.rows.append(metrics.elidedText(rest, Qt.ElideRight, self.width()))
                break
            part = self.text.encode("utf-16-le")[start * 2:(start + line.textLength()) * 2]
            self.rows.append(part.decode("utf-16-le", "ignore").strip())
        layout.endLayout()
        self.step = int(metrics.height()) + 2
        height = max(1, len(self.rows)) * self.step + 2
        if height != self.height():
            self.setFixedHeight(height)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(font(18))
        p.setPen(QColor(T["fg"]))
        for index, text in enumerate(self.rows):
            p.drawText(QRectF(0, index * self.step, self.width() + 4, self.step),
                       Qt.AlignVCenter | Qt.TextSingleLine, text)


CELL, GAP = 104, 8


def columns_for(width):
    """Сколько плиток помещается в ряд: от трёх до семи."""
    return max(3, min(7, (width + GAP) // (CELL + GAP)))


class Tiles(QWidget):
    """Сетка превью, которая добавляет столбцы по мере растягивания окна."""

    def __init__(self, items):
        super().__init__()
        self.items, self.columns = list(items), 0
        for item in self.items:
            item.setParent(self)
        self.setMinimumWidth(3 * (CELL + GAP) - GAP)

    def resizeEvent(self, _):
        self.columns = columns_for(self.width())
        used = max(1, min(self.columns, len(self.items)))
        left = max(0, (self.width() - used * (CELL + GAP) + GAP) // 2)
        for index, item in enumerate(self.items):
            row, column = divmod(index, self.columns)
            item.move(left + column * (CELL + GAP), row * (CELL + GAP))
        rows = -(-len(self.items) // self.columns)
        self.setMinimumHeight(max(0, rows * (CELL + GAP) - GAP))


class Loader(QWidget):
    """Пока раздел грузится, по пустым плиткам волной переливается капля."""

    def __init__(self, text, single=False):
        super().__init__()
        self.text, self.single = text, single  # аватар один: и плитка одна
        self.setAccessibleName(text)
        self.setMinimumHeight(180)
        self.born = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(16)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        t = time.monotonic() - self.born
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        dots = "." * (1 + int(t * 2.5) % 3)
        width = p.fontMetrics().horizontalAdvance(self.text + "...")
        p.drawText(QRectF((self.width() - width) / 2, 4, width + 8, 22), Qt.AlignVCenter,
                   self.text + dots)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(0, 26, self.width(), 18), Qt.AlignCenter,
                   "Разделы можно переключать, загрузка не прервётся")
        columns = 1 if self.single else columns_for(self.width() - 7)
        rows = 1 if self.single else max(1, min(4, (self.height() - 56 + GAP) // (CELL + GAP)))
        left = (self.width() - columns * (CELL + GAP) + GAP) / 2
        for row in range(rows):
            for column in range(columns):
                rect = QRectF(left + column * (CELL + GAP), 56 + row * (CELL + GAP), CELL, CELL)
                shape = QPainterPath()
                shape.addRoundedRect(rect, 17, 17)
                p.save()
                p.setClipPath(shape, Qt.IntersectClip)
                p.fillRect(rect, QColor(T["card"]))
                phase = t * 2.4 - (column + row) * .6
                level = .08 + .62 * ((math.sin(phase) + 1) / 2) ** 2
                top = rect.bottom() - rect.height() * level
                wave = QPainterPath(QPointF(rect.left(), rect.bottom()))
                for step in range(14):
                    x = rect.left() + step * CELL / 13
                    wave.lineTo(x, top + math.sin(step * .55 + t * 4 + column) * 4)
                wave.lineTo(rect.right(), rect.bottom())
                color = QColor(T["ac"])
                color.setAlphaF(.12 + .45 * level)
                p.fillPath(wave, color)
                p.restore()
