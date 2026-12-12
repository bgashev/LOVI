"""Плашка «В разработке» для LOVI Cut, LOVI PDF, LOVI Word и LOVI Grid.

Своих программ у этих инструментов пока нет: страница честно говорит, что инструмент в работе.
Стиль эталона: шапка, одна плоская плашка, иллюстрация с матовым стеклом и капсула-статус
на прохладной подложке, по которой медленно проходит блик."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

from . import voiceparts
from .parts import font
from .studio import TOP, FullPage
from .toolparts import icon_path, painter
from .typeface import display
from .voiceparts import badge, cool, flat, header, place_header
from .widgets import T

SIDE = 22
WIDE = 520
HIGH = 360
STATUS = "В разработке"

# ключ инструмента → название, что это будет, строка про будущее
TEXTS = {
    "editor": ("LOVI Cut", "Свой видеоредактор", "Монтаж в стиле LOVI: дорожки, титры, звук"),
    "viewpdf": ("LOVI PDF", "Свой редактор PDF", "Читать, править страницы, защищать паролем"),
    "wordcraft": ("LOVI Word", "Свой редактор документов", "Тексты, стили и таблицы в DOCX"),
    "gridcraft": ("LOVI Grid", "Свои таблицы", "Формулы, сортировка, XLSX и CSV"),
}


def _sign(p, name, rect, colour):
    """Значок инструмента внутри стекла иллюстрации."""
    p.save()
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24, rect.height() / 24)
    p.setPen(QPen(QColor(colour), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(icon_path(name.partition(":")[2]))
    p.restore()


def art(glyph):
    voiceparts.EXTRA.setdefault("soon:" + glyph, _sign)
    return badge("soon:" + glyph)


def _clock(p, centre, size, colour, turn):
    """Часики в капсуле: стрелка медленно идёт по кругу."""
    p.save()
    p.setPen(QPen(QColor(colour), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    radius = size / 2
    p.drawEllipse(centre, radius, radius)
    p.drawLine(centre, QPointF(centre.x(), centre.y() - radius * .55))
    angle = turn * 2 * math.pi
    p.drawLine(centre, QPointF(centre.x() + math.sin(angle) * radius * .7,
                               centre.y() - math.cos(angle) * radius * .7))
    p.restore()


class SoonPage(FullPage):
    want, least = (900, 700), (760, 640)
    key = ""

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.phase = 0.0
        self.note = ""
        self.ticker = QTimer(self)
        self.ticker.setInterval(33)
        self.ticker.timeout.connect(self.tick)
        self.arrange()

    # --- блик по капсуле живёт, только пока страницу видно ---
    def showEvent(self, event):
        super().showEvent(event)
        self.ticker.start()

    def hideEvent(self, event):
        self.ticker.stop()
        super().hideEvent(event)

    def tick(self):
        self.phase = (self.phase + 0.033 / 4.0) % 1.0   # один проход за четыре секунды
        self.update(self.pill().adjusted(-4, -4, 4, 4).toAlignedRect())

    # --- геометрия ---
    def card(self):
        high = min(HIGH, self.height() - TOP - 96)
        wide = min(WIDE, self.width() - 2 * SIDE)
        return QRectF((self.width() - wide) / 2, TOP + 56 + (self.height() - TOP - 76 - high) / 2,
                      wide, high)

    def pill(self):
        card = self.card()
        wide = 196
        return QRectF(card.center().x() - wide / 2, card.bottom() - 84, wide, 44)

    def arrange(self):
        if hasattr(self, "ticker"):
            place_header(self, TOP, SIDE)

    def paintEvent(self, _):
        p = painter(self)
        name, headline, line = TEXTS[self.key]
        header(p, name, STATUS, TOP, SIDE)
        card = self.card()
        flat(p, card, 30)
        hero = 116 if card.height() >= 340 else 88
        p.drawImage(QRectF(card.center().x() - hero / 2, card.y() + 20, hero, hero), art(self.key))
        y = card.y() + 30 + hero
        p.setFont(display(17))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(card.x(), y, card.width(), 28), Qt.AlignCenter, headline)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.x() + 24, y + 32, card.width() - 48, 18), Qt.AlignCenter, line)
        self.paint_pill(p)
        under = self.note or "Появится в одном из следующих обновлений"
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.x() + 16, card.bottom() - 32, card.width() - 32, 16), Qt.AlignCenter,
                   p.fontMetrics().elidedText(under, Qt.ElideRight, int(card.width() - 32)))

    def paint_pill(self, p):
        rect = self.pill()
        shape = QPainterPath()
        shape.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawPath(shape)
        # мягкий блик проходит слева направо
        p.setClipPath(shape)
        sweep = rect.x() - 80 + (rect.width() + 160) * self.phase
        light = QColor(255, 255, 255, 30 if QColor(T["bg"]).lightness() < 128 else 150)
        glow = QLinearGradient(sweep - 60, 0, sweep + 60, 0)
        glow.setColorAt(0, QColor(255, 255, 255, 0))
        glow.setColorAt(.5, light)
        glow.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, glow)
        p.restore()
        p.setFont(font(13))
        wide = p.fontMetrics().horizontalAdvance(STATUS)
        left = rect.center().x() - (wide + 26) / 2
        _clock(p, QPointF(left + 8, rect.center().y()), 15, T["fg"], self.phase)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left + 26, rect.y(), wide + 2, rect.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   STATUS)

    # --- файлы сюда не берём ---
    def add(self, paths):
        if paths:
            self.note = f"{self.title} ещё в разработке: открыть файл пока нечем"
            self.update()

    def take(self, paths):
        self.add(paths)

    def clear(self):
        self.note = ""

    def refresh(self):
        super().refresh()
        self.note = ""

    def loaded(self):
        return False


class CutPage(SoonPage):
    key, title = "editor", "LOVI Cut"


class PdfPage(SoonPage):
    key, title = "viewpdf", "LOVI PDF"


class WordPage(SoonPage):
    key, title = "wordcraft", "LOVI Word"


class GridPage(SoonPage):
    key, title = "gridcraft", "LOVI Grid"
