"""Кнопки и плашки редактора."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..analysis.icons import IconButton, draw
from ..studio import card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import glyphs


class Tool(QAbstractButton):
    """Квадратная кнопка общей плашки со своим рисунком."""

    def __init__(self, kind, tip, slot, parent, key=""):
        super().__init__(parent)
        self.kind, self.on = kind, False
        self.setToolTip(tip + (f"  ·  {key}" if key else ""))
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: slot())

    def set_on(self, on):
        if on != self.on:
            self.on = on
            self.update()

    def sizeHint(self):
        return QSize(40, 40)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.on or self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            fill = QColor(T["card"])
            if not self.on:
                fill.setAlpha(140)
            p.setBrush(fill)
            p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        ink = QColor(T["ac"] if self.on and self.kind == "pen" else T["fg"])
        if not self.isEnabled():
            ink.setAlpha(80)
        self.sign(p, QRectF(self.rect()), ink)

    def sign(self, p, box, ink):
        c, kind = box.center(), self.kind
        pen = QPen(ink, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.save()
        if kind.startswith("note"):
            level = int(kind[4:])
            path = glyphs.note(level)
            size = .023 if level else .03
            own = path.boundingRect()
            p.translate(c.x() - own.center().x() * size, c.y() - own.center().y() * size)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind in ("flat", "sharp", "natural", "rest4"):
            path = glyphs.shape(kind)
            own, size = path.boundingRect(), .028 if kind != "rest4" else .026
            p.translate(c.x() - own.center().x() * size, c.y() - own.center().y() * size)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind == "dot":
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(c, 3, 3)
        elif kind in ("tie", "slur"):
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            lift = 7 if kind == "slur" else 4
            path = QPainterPath(QPointF(c.x() - 11, c.y() + 1))
            path.cubicTo(c.x() - 5, c.y() - lift, c.x() + 5, c.y() - lift, c.x() + 11, c.y() + 1)
            p.drawPath(path)
            if kind == "tie":
                p.setPen(Qt.NoPen)
                p.setBrush(ink)
                p.drawEllipse(QPointF(c.x() - 11, c.y() + 6), 3.2, 2.5)
                p.drawEllipse(QPointF(c.x() + 11, c.y() + 6), 3.2, 2.5)
        elif kind == "tuplet":
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawPolyline([QPointF(c.x() - 12, c.y() + 1), QPointF(c.x() - 12, c.y() - 3), QPointF(c.x() - 6, c.y() - 3)])
            p.drawPolyline([QPointF(c.x() + 12, c.y() + 1), QPointF(c.x() + 12, c.y() - 3), QPointF(c.x() + 6, c.y() - 3)])
            p.setFont(face(14, 800))
            p.drawText(box.translated(0, -2), Qt.AlignCenter, "3")
        elif kind.startswith("voice"):
            p.setPen(ink)
            p.setFont(face(14, 800))
            p.drawText(box, Qt.AlignCenter, kind[5:])
        elif kind == "pen":
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolygon([c + QPointF(*d) for d in ((-9, 9), (-7, 3), (4, -8), (8, -4), (-3, 7))])
            p.drawLine(c + QPointF(1, -5), c + QPointF(5, -1))
        else:
            draw(p, kind, QRectF(c.x() - 10, c.y() - 10, 20, 20), ink)
        p.restore()


class NoteCard(QWidget):
    """Плашка у выбранной ноты."""
    asked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.title = ""
        self.tools = [Tool(kind, tip, lambda name=name: self.asked.emit(name), self, key) for kind, tip, name, key in (
            ("down", "Октавой ниже", "octave-", "Ctrl+↓"), ("up", "Октавой выше", "octave+", "Ctrl+↑"),
            ("hands", "В другую руку", "hand", "H"), ("bin", "Удалить", "drop", "Del"))]
        self.name = IconButton("", "", lambda: self.asked.emit("respell"), "flat", self)
        self.name.setToolTip("Записать другим именем: до-диез или ре-бемоль")
        self.name.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def show_at(self, title, spot, area):
        self.name.setText(title)
        wide = self.name.sizeHint().width()
        w, h = wide + 4 * 38 + 14, 48
        x = max(area.left() + 6, min(area.right() - w - 6, spot.center().x() - w / 2))
        y = spot.top() - h - 34
        if y < area.top() + 4:
            y = spot.bottom() + 34
        self.name.setGeometry(5, 5, wide, 38)
        for n, item in enumerate(self.tools):
            item.setGeometry(wide + 7 + n * 38, 5, 38, 38)
        self.setGeometry(int(x), int(y), w, h)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 24)


class Song(QWidget):
    """«Пьеса»: тональность, размер, темп и такты."""
    asked = Signal(str)
    ROWS = (("key", "Тональность"), ("meter", "Размер"), ("bpm", "Темп"), ("bars", "Такты"))

    def __init__(self, parent):
        super().__init__(parent)
        self.pick, self.less, self.more = {}, {}, {}
        for name, title in self.ROWS:
            if name in ("key", "meter"):
                self.pick[name] = IconButton("", "", lambda name=name: self.asked.emit(name), "flat", self)
                self.pick[name].setAccessibleName(title)
            else:
                self.less[name] = Tool("out", title + ": меньше", lambda name=name: self.asked.emit(name + "-"), self)
                self.more[name] = Tool("in", title + ": больше", lambda name=name: self.asked.emit(name + "+"), self)
                for item in (self.less[name], self.more[name]):
                    item.setAutoRepeat(True)
        self.values = {}
        self.hide()

    def show_values(self, values, right, top):
        self.values = values
        w, h = 292, 24 + 52 * len(self.ROWS)
        self.setGeometry(int(right - w), int(top), w, h)
        for n, (name, _) in enumerate(self.ROWS):
            y = 12 + n * 52
            if name in self.pick:
                item = self.pick[name]
                item.setText(values[name])
                wide = item.sizeHint().width()
                item.setGeometry(w - 18 - wide, y + 6, wide, 40)
            else:
                self.more[name].setGeometry(w - 60, y + 6, 40, 40)
                self.less[name].setGeometry(w - 148, y + 6, 40, 40)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 22)
        for n, (name, title) in enumerate(self.ROWS):
            y = 12 + n * 52
            text(p, QRectF(20, y, 130, 52), title, 13, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            if name in self.pick:
                p.drawRoundedRect(QRectF(self.pick[name].geometry()).adjusted(-2, -2, 2, 2), 22, 22)
            else:
                p.drawRoundedRect(QRectF(self.width() - 150, y + 4, 132, 44), 22, 22)
                text(p, QRectF(self.width() - 108, y, 48, 52), self.values.get(name, ""), 14, None, 700)
