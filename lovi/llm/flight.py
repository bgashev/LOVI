"""Слова просьбы становятся действием: «до 25 мб» отрывается от реплики и прилетает в карточку.
Сразу видно, что из сказанного понято."""
import math
import re

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from ..widgets import T
from . import lens, route

FLY, LAG = 520, 110      # мс: полёт и задержка между словами
MOST = 4
POOR = {"слишком", "нужен", "нужна", "много", "есть"}     # эти слова сами ни о чём не говорят
VALUE = r"(?:до |на |в |x|х|×)?\d+(?:[.,:]\d+)?\s*(?:мб|мегабайт\w*|кб|гб|раз\w*|%|процент\w*|сек\w*|мин\w*|час\w*|полутон\w*|тон\w*|градус\w*|bpm)?"


def pieces(question, steps):
    """[(слова из просьбы, номер шага)]: число и формат важнее, иначе самое похожее на действие слово."""
    low, taken, found = question.lower().replace("ё", "е"), [], []

    def take(start, end, step):
        said = question[start:end].strip(" ,.!?")
        if said and not any(start < b and a < end for a, b in taken):
            taken.append((start, end))
            found.append((said, step))

    words = [m for m in re.finditer(r"[a-zа-я0-9:]+", low)
             if not route.FILLER.fullmatch(m[0]) and not route.PLAIN.match(m[0]) and m[0] not in POOR]
    for number, (key, args) in enumerate(steps):
        rows = [route._marks(said) for name, _, examples in route.EXAMPLES if name == key
                for said in examples.split(";")]
        best, value = None, 1.0
        for word in words:
            if any(a <= word.start() < b for a, b in taken):
                continue
            marks = route._marks(word[0])
            score = max((sum(min(v, row[m]) for m, v in marks.items() if m in row) for row in rows), default=0)
            if score > value:
                best, value = word, score
        if best is not None:
            take(best.start(), best.end(), number)
        for wanted in (args or {}).values():
            if isinstance(wanted, bool) or wanted in ("", None):
                continue
            text = str(wanted).lower()
            spot = re.search(r"\b" + re.escape(text) + r"\b", low) if isinstance(wanted, str) else None
            if spot is None and isinstance(wanted, (int, float)):
                spot = next((m for m in re.finditer(VALUE, low) if f"{wanted:g}" in m[0].replace(",", ".")), None)
            if spot is not None:
                take(spot.start(), spot.end(), number)
    return found[:MOST]


class Words(QWidget):
    """Прозрачный слой поверх разговора, живёт меньше секунды."""

    def __init__(self, parent, flights):
        """flights: [(слова, откуда QRectF, куда QPointF)] в координатах parent."""
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.flights, self.time = flights, 0.0
        self.whole = FLY + LAG * (len(flights) - 1)
        self.over = False
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(self.whole)
        self.move_.setStartValue(0.0)
        self.move_.setEndValue(float(self.whole))
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.land)
        QTimer.singleShot(self.whole + 700, self, self.land)     # страховка: слой не должен остаться
        self.show()
        self.raise_()
        self.move_.start()

    def step(self, value):
        self.time = float(value)
        self.update()

    def land(self):
        if not self.over:
            self.over = True
            self.move_.stop()
            self.hide()
            self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = lens.font(13, True)
        p.setFont(font)
        for number, (words, start, end) in enumerate(self.flights):
            t = (self.time - number * LAG) / FLY
            if not 0 <= t < 1:
                continue
            k = 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2
            at = start.center() + (end - start.center()) * k - QPointF(0, math.sin(t * math.pi) * 30)
            wide = QFontMetricsF(font).horizontalAdvance(words) + 22
            box = QRectF(at.x() - wide / 2, at.y() - 14, wide, 28)
            p.setOpacity(min(1.0, t * 8) * (1.0 if t < .86 else (1 - t) / .14))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(box, 11, 11)
            p.setPen(QColor(T["on"]))
            p.drawText(box, Qt.AlignCenter, words)
        p.end()


def spot(text, words, parent):
    """Где эти слова стоят в реплике: прямоугольник в координатах parent."""
    cursor = text.document().find(words)
    if cursor.isNull():
        return None
    end = text.cursorRect(cursor)
    cursor.setPosition(cursor.selectionStart())
    begin = text.cursorRect(cursor)
    if abs(end.top() - begin.top()) > 4:        # перенеслось на другую строку
        end = begin.translated(60, 0)
    at = text.viewport().mapTo(parent, QPoint(begin.left(), begin.top()))
    return QRectF(at.x(), at.y(), max(12, end.left() - begin.left()), begin.height())


def launch(page, mine, card, question, steps):
    """Запустить полёт из реплики mine в карточку card. Не вышло измерить — просто без полёта."""
    from .chain import Thread
    flights = []
    for words, number in pieces(question, steps):
        start = spot(mine.text, words, page)
        if start is None:
            continue
        if isinstance(card, Thread) and number < len(card.steps):
            goal = card.steps[number].mapTo(page, QPoint(130, 26))
        else:
            goal = card.mapTo(page, QPoint(min(170, card.width() // 2), min(44, card.height() // 2)))
        flights.append((words, start, QPointF(goal)))
    if flights:
        return Words(page, flights)
    return None
