"""Переключатель «LOVI AI / Инструменты» в шапке окна.

На главных страницах — с подписями. Внутри инструмента сворачивается до двух значков,
чтобы не спорить с названием и кнопками инструмента; вышли — подписи возвращаются."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T, animate, groove, thumb

AI, TOOLS = 0, 1
NAMES = ("LOVI AI", "Инструменты")
HIGH, PAD = 30, 3
AIR, ICON = 30, 34   # поля вокруг подписи; ширина сегмента-значка


def spark(p, at, size, colour):
    """Четырёхлучевая искра — значок LOVI AI."""
    def star(centre, r):
        path = QPainterPath(centre + QPointF(0, -r))
        for k in range(4):
            a = math.pi / 2 * (k + 1) - math.pi / 2
            end = centre + QPointF(math.cos(a) * r, math.sin(a) * r)
            path.quadTo(centre, end)
        return path
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawPath(star(at + QPointF(-1, 1), size))
    p.drawPath(star(at + QPointF(size * .85, -size * .7), size * .45))


def tiles(p, at, size, colour):
    p.setPen(QPen(colour, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    side = size * .78
    for x in (-side - 1, 1):
        for y in (-side - 1, 1):
            p.drawRoundedRect(QRectF(at.x() + x, at.y() + y, side, side), 2, 2)


class Switcher(QWidget):
    picked = Signal(int)
    def __init__(self, parent):
        super().__init__(parent)
        self.current, self.folded = AI, False
        self.slide, self.fold, self.over = 0.0, 0.0, -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("LOVI AI и инструменты")
        self.said, self.talk, self.talking = None, 0.0, None      # слова с другого устройства и насколько они видны
        self.moving = self.animation(lambda v: self.put("slide", v))
        self.place()

    def animation(self, step):
        a = QVariantAnimation(self)
        a.setDuration(420)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(lambda v: step(float(v)))
        return a

    def put(self, name, value):
        setattr(self, name, value)
        self.update()

    def go(self, animation, start, end):
        animation.stop()
        if not self.isVisible():
            animation.valueChanged.emit(end)
            return
        animation.setStartValue(float(start))
        animation.setEndValue(float(end))
        animation.start()

    def set(self, current, folded):
        if current != self.current:
            self.current = current
            self.go(self.moving, self.slide, current)
        if folded != self.folded:
            self.folded = folded
        for i, name in enumerate(NAMES):
            if self.fold > .5 and i == self.over:
                self.setToolTip(name)

    def widths(self):
        """Каждая кнопка занимает ровно столько, сколько нужно её подписи."""
        metrics = QFontMetricsF(font(11))
        return [wide + (ICON - wide) * self.fold
                for wide in (metrics.horizontalAdvance(name) + AIR for name in NAMES)]

    # --- сообщение на месте переключателя ---
    speaking = False

    def say(self, message):
        """Уступить место словам (None — вернуться). Кнопки тают, шапка раздвигается, проступают слова; назад наоборот."""
        if message is not None:
            self.said = message
            self.turn(True)
        if self.talking is not None:
            self.talking.stop()
        self.talking = animate(self, float(self.talk), 0.0 if message is None else 1.0, 420, self.fade, QEasingCurve.InOutQuad, lambda: setattr(self, "talking", None))

    def fade(self, value):
        self.talk = value
        if self.speaking and value < .5 and self.talking is not None and self.talking.endValue() == 0:
            self.turn(False)
        self.update()

    def turn(self, on):
        self.speaking = on
        head = getattr(self.parentWidget(), "head", None)
        if head is not None:
            head.arrange()

    def width_when(self, folded):
        return self.said.wide(folded) if self.speaking else self.tabs_when(folded)

    def tabs_when(self, folded):
        metrics = QFontMetricsF(font(11))
        return PAD * 2 + sum(ICON if folded else metrics.horizontalAdvance(name) + AIR for name in NAMES)

    def place(self):
        self.setFixedSize(round(self.width_when(self.folded)), HIGH)

    def lay(self, x, width):
        """Место и ширину даёт шапка (headrow); насколько свёрнут, видно по самой ширине."""
        full, small = self.tabs_when(False), self.tabs_when(True)
        if not self.speaking:
            self.fold = max(0.0, min(1.0, (full - width) / (full - small)))
        spot = QRect(round(x), 12, round(x + width) - round(x), HIGH)
        if spot != self.geometry():
            self.setFixedSize(spot.size())
            self.move(spot.topLeft())
            self.update()

    def box(self, i):
        wide = self.widths()
        return QRectF(PAD + sum(wide[:i]), PAD, wide[i], HIGH - PAD * 2)

    def index(self, pos):
        return AI if pos.x() < self.box(1).left() else TOOLS

    def mouseMoveEvent(self, event):
        over = self.index(event.position())
        if over != self.over:
            self.over = over
            self.setToolTip(NAMES[over] if self.fold > .5 else "")
            self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def mousePressEvent(self, event):
        pass   # не тащим окно за переключатель

    def mouseReleaseEvent(self, event):
        if not self.speaking and event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.index(event.position()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            return self.picked.emit(AI if event.key() == Qt.Key_Left else TOOLS)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.picked.emit(1 - self.current)
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        night = QColor(T["bg"]).lightness() < 128
        if self.talk > 0 and self.said is not None:
            heard = max(0.0, self.talk * 2 - 1)
            if heard:
                p.setOpacity(heard)
                self.said.paint(p, QRectF(self.rect()).translated(0, 5 * (1 - heard)))
            if self.talk >= .5:
                return p.end()
        clear, back = 1 - min(1.0, self.talk * 2), QRectF(self.rect())
        if self.talk > 0:                           # кнопки тают на своём месте, пока вокруг расступаются
            wide = sum(self.widths()) + PAD * 2
            back = QRectF((self.width() - wide) / 2, 0, wide, self.height())
            p.setOpacity(clear)
        if night:                                   # чёрная плашка, как у кнопок слева; выбранный раздел тёмно-серый
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#000000"))
            p.drawRoundedRect(back, 12, 12)
        else:
            groove(p, back, 12)
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 12, 12)
        p.translate(back.left(), 0)
        first, second = self.box(0), self.box(1)
        k = self.slide
        pill = QRectF(first.x() + (second.x() - first.x()) * k, first.y(),
                      first.width() + (second.width() - first.width()) * k, first.height())
        if night:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#242322"))
            p.drawRoundedRect(pill, 9, 9)
        else:
            thumb(p, pill, 9)
        words = max(0.0, 1.0 - self.fold * 1.8)   # подписи гаснут раньше, чем сойдутся значки
        for i, name in enumerate(NAMES):
            here = self.box(i)
            near = 1.0 - min(1.0, abs(k - i))
            colour = QColor(T["fg" if near > .5 or self.over == i else "mu"])
            if words > 0:
                p.setOpacity(words * clear)
                p.setPen(colour)
                p.setFont(font(11))
                p.drawText(here, Qt.AlignCenter, name)
            if words < 1:   # свёрнут: вместо подписей значки
                p.setOpacity((1 - words) * clear)
                (spark if i == AI else tiles)(p, here.center(), 6.0, colour)
            p.setOpacity(clear)
        p.end()
