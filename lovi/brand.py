"""Имя программы: «LOVI» и «Studio» в акцентной пилюле."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from .typeface import display
from .widgets import T

NAME, SHORT, TAIL = "LOVI Studio", "LOVI", "Studio"


def pill_size(size):
    """Размер пилюли рядом со словом «LOVI» кегля size."""
    face = display(size, QFont.Black)
    wide = QFontMetricsF(face).horizontalAdvance(TAIL)
    return wide + size * .9, size * 1.5


def pill(p, x, middle, size, open_=1.0):
    """Пилюля с «Studio»; open_ — насколько она уже развернулась слева направо."""
    wide, high = pill_size(size)
    shown = high + (wide - high) * open_ if open_ < 1 else wide * open_  # из капли в пилюлю
    if open_ <= 0:
        return
    body = QRectF(x, middle - high / 2, shown, high)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]))
    p.drawRoundedRect(body, high / 2, high / 2)
    p.setClipRect(body.adjusted(0, 0, -size * .2, 0), Qt.IntersectClip)
    p.setPen(QColor(T["on"]))
    p.setFont(display(size, QFont.Black))
    p.drawText(QRectF(x, body.top(), wide, high), Qt.AlignCenter, TAIL)
    p.restore()


def icon_pixmap():
    """Значок программы: тёмный квадрат, «LOVI» и под ним короткая акцентная пилюля."""
    pix = QPixmap(256, 256)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#1B1715"))
    p.drawRoundedRect(0, 0, 256, 256, 62, 62)
    word = QPainterPath()  # контуром: буквы одинаковы на любой системе
    word.setFillRule(Qt.WindingFill)
    word.addText(0, 0, display(64, QFont.Black), SHORT)
    box = word.boundingRect()
    wide = 184.0
    k = wide / box.width()
    high = box.height() * k
    gap, tall = 22, 62  # плашка со «STUDIO»
    top = (256 - (high + gap + tall)) / 2
    p.save()
    p.translate(128 - wide / 2, top)
    p.scale(k, k)
    p.translate(-box.left(), -box.top())
    p.fillPath(word, QColor("#F5F0EA"))
    p.restore()
    p.setBrush(QColor("#FF7262"))  # цвет значка не зависит от выбранного в настройках
    plate = QRectF(128 - 92, top + high + gap, 184, tall)
    p.drawRoundedRect(plate, tall / 2, tall / 2)
    under = QPainterPath()
    under.setFillRule(Qt.WindingFill)
    under.addText(0, 0, display(64, QFont.Black), TAIL.upper())
    box = under.boundingRect()
    k = min(150 / box.width(), 34 / box.height())
    p.translate(plate.center())
    p.scale(k, k)
    p.translate(-box.center())
    p.fillPath(under, QColor("#1B1715"))
    p.end()
    return pix


class Caption(QWidget):
    """Подпись в левом верхнем углу. Мышь пропускает: за верх окно перетаскивают."""
    SIZE = 15

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName(NAME)
        self.word = QFontMetricsF(display(self.SIZE, QFont.Black)).horizontalAdvance(SHORT)
        self.setFixedSize(int(self.word + 7 + pill_size(10)[0]) + 2, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(display(self.SIZE, QFont.Black))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 0, self.word + 4, self.height()), Qt.AlignLeft | Qt.AlignVCenter, SHORT)
        pill(p, self.word + 7, self.height() / 2, 10)
