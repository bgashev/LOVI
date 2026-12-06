"""Живая подсказка в пустом поле LOVI AI: одно слово, раз в три секунды сменяется через размытие."""
from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter

from ..mosaic import blurred
from ..widgets import T

EVERY = 3000   # мс между словами
CHANGE = 700   # мс на смену
PAD = 12       # поле вокруг слова, чтобы размытию было куда расползтись

# начала запросов — только то, что программа и правда умеет
ALL = ("Скачай", "Сгенерируй", "Напиши", "Улучши", "Сократи", "Нарисуй", "Озвучь", "Переведи",
       "Сожми", "Конвертируй", "Обрежь", "Удали", "Увеличь", "Распознай", "Сочини", "Сними",
       "Объясни", "Придумай", "Соедини", "Разбери")
WORDS = {"auto": ALL,
         "text": ("Напиши", "Сократи", "Улучши", "Переведи", "Объясни", "Придумай", "Перепиши"),
         "image": ("Нарисуй", "Изобрази", "Сгенерируй", "Придумай"),
         "video": ("Сними", "Сгенерируй", "Оживи", "Покажи"),
         "voice": ("Озвучь", "Прочитай", "Произнеси"),
         "music": ("Сочини", "Сыграй", "Спой", "Сгенерируй"),
         "shape": ("Слепи", "Собери", "Вырежи", "Сделай")}


class Hint:
    """Рисуется самим полем; поле зовёт paint() из своего paintEvent."""

    def __init__(self, field):
        self.field = field
        self.words, self.index, self.old = ALL, 0, None
        self.since = QElapsedTimer()
        self.pictures = {}
        self.turn = QTimer(field)
        self.turn.setInterval(EVERY)
        self.turn.timeout.connect(self.next)
        self.frames = QTimer(field)
        self.frames.setInterval(16)
        self.frames.timeout.connect(self.step)

    def word(self) -> str:
        return self.words[self.index % len(self.words)] + "…"

    def set_mode(self, mode):
        words = WORDS.get(mode, ALL)
        if words != self.words:
            old = self.word()
            self.words, self.index = words, 0
            self._change(old)

    def next(self):
        if not self.field.document().isEmpty():
            return  # человек печатает: слово не крутим
        old = self.word()
        self.index = (self.index + 1) % len(self.words)
        self._change(old)

    def _change(self, old):
        self.old = old
        self.since.start()
        if self.field.isVisible():
            self.frames.start()
        self.field.viewport().update()

    def step(self):
        if self.since.elapsed() >= CHANGE:
            self.old = None
            self.frames.stop()
        self.field.viewport().update()

    def show(self):
        self.turn.start()

    def hide(self):
        self.turn.stop()
        self.frames.stop()
        self.old = None

    def _picture(self, word):
        field = self.field
        ratio = field.devicePixelRatioF()
        key = (word, field.font().pixelSize(), field.font().pointSizeF(), ratio, T["mu"])
        if key not in self.pictures:
            metrics = QFontMetricsF(field.font())
            wide = metrics.horizontalAdvance(word) + 2 * PAD
            high = metrics.height() + 2 * PAD
            image = QImage(round(wide * ratio), round(high * ratio),
                           QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(ratio)
            image.fill(Qt.transparent)
            q = QPainter(image)
            q.setRenderHint(QPainter.TextAntialiasing)
            q.setFont(field.font())
            q.setPen(QColor(T["mu"]))
            q.drawText(QPointF(PAD, PAD + metrics.ascent()), word)
            q.end()
            self.pictures[key] = image
        return self.pictures[key]

    def _draw(self, p, word, amount, alpha, lift):
        if alpha <= .01:
            return
        image = self._picture(word)
        size = image.deviceIndependentSize()
        soft = blurred(image, amount)
        spot = self.field.cursorRect()
        p.setOpacity(alpha)
        p.drawImage(QRectF(spot.x() + 3 - PAD,
                           spot.center().y() - size.height() / 2 + lift,
                           size.width(), size.height()), soft, QRectF(soft.rect()))

    def paint(self):
        if not self.field.document().isEmpty():
            return
        p = QPainter(self.field.viewport())
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = 1.0 if self.old is None else min(1.0, self.since.elapsed() / CHANGE)
        if self.old is not None:  # прежнее уходит вверх и расплывается
            gone = min(1.0, t / .6)
            self._draw(p, self.old, 9 * gone, 1 - gone, -9 * gone)
        come = max(0.0, (t - .25) / .75)  # новое выплывает снизу и наводится на резкость
        eased = 1 - (1 - come) ** 3
        self._draw(p, self.word(), 9 * (1 - eased), eased, 9 * (1 - eased))
        p.end()
