"""Имя программы: «LOVI» и «Studio» в акцентной пилюле."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from .typeface import display
from .widgets import T

NAME, SHORT, TAIL = "LOVI Studio", "LOVI", "Studio"
CORAL = "#FF5C39"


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


def counters(word, k):
    """Просветы внутри букв (в «LOVI» это середина «O»); k — во сколько раз увеличат."""
    shapes = word.toSubpathPolygons(QTransform.fromScale(k, k))  # крупно, чтобы без граней
    inside = QPainterPath()
    for shape in shapes:
        box = shape.boundingRect()
        if any(other.boundingRect() != box and other.boundingRect().contains(box)
               for other in shapes):
            inside.addPolygon(shape)
    return QTransform.fromScale(1 / k, 1 / k).map(inside)


def icon_pixmap():
    """Значок программы: тёмный квадрат, «LOVI» по центру, середина «O» коралловая."""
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
    k = 200.0 / box.width()
    p.translate(128, 128)
    p.scale(k, k)
    p.translate(-box.center())
    p.fillPath(word, QColor("#F5F0EA"))
    p.fillPath(counters(word, k), QColor(CORAL))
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
