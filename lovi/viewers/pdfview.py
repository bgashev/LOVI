"""Детали LOVI PDF в стиле эталона: капсулы действий, стол «Страницы» и пустой экран."""
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QBoxLayout, QWidget

from ..loader import card
from ..parts import font
from ..showcase import glass
from ..widgets import T

COLOURS = ("#FF5C39", "#2F9E6E", "#6D7BD8", "#E0A12E", "#C4539B", "#3D9BB5")
CELL_W, CELL_H = 122, 160


class Cap(QWidget):
    """Общая подложка: кнопки одной смысловой группы, группы разделяет черта."""
    PAD = 6

    def __init__(self, parent, vertical=False):
        super().__init__(parent)
        self.vertical, self.cuts = vertical, []
        self.row = QBoxLayout(QBoxLayout.TopToBottom if vertical else QBoxLayout.LeftToRight, self)
        edge = self.PAD + 6  # место под тень
        self.row.setContentsMargins(edge, edge, edge, edge)
        self.row.setSpacing(2)

    def add(self, *items):
        for item in items:
            self.row.addWidget(item, 0, Qt.AlignCenter)

    def divider(self):
        cut = QWidget()
        cut.setFixedSize(*((22, 9) if self.vertical else (13, 22)))
        self.row.addWidget(cut, 0, Qt.AlignCenter)
        self.cuts.append(cut)

    def fit(self):
        self.row.activate()
        self.resize(self.sizeHint())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        card(p, rect, min(rect.width(), rect.height()) / 2)
        p.setPen(QPen(QColor(T["line"]), 1))
        for cut in self.cuts:
            c = QPointF(cut.geometry().center())
            if self.vertical:
                p.drawLine(c + QPointF(-10, .5), c + QPointF(10, .5))
            else:
                p.drawLine(c + QPointF(.5, -10), c + QPointF(.5, 10))


class Sheets(QWidget):
    """Стол всех листов: клик выбирает, перетаскивание переставляет, точка — из какого файла."""
    moved = Signal(int, int)
    picked = Signal()
    opened = Signal(int)

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.chosen, self.press, self.drag, self.point, self.over = set(), None, None, QPoint(), -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Все листы")

    def columns(self):
        return max(1, self.width() // CELL_W)

    def cell(self, i):
        columns = self.columns()
        wide = self.width() / columns
        return QRectF((i % columns) * wide, 6 + (i // columns) * CELL_H, wide, CELL_H)

    def count(self):
        return self.viewer.thumbs.count()

    def fit(self, width):
        columns = max(1, width // CELL_W)
        self.resize(width, 12 + -(-self.count() // columns) * CELL_H)
        self.update()

    def at(self, point):
        return next((i for i in range(self.count()) if self.cell(i).contains(point)), -1)

    def mousePressEvent(self, event):
        i = self.at(event.position())
        if event.button() == Qt.LeftButton and i >= 0:
            self.press = (event.position(), i)

    def mouseMoveEvent(self, event):
        self.over = self.at(event.position())
        if self.press and (event.position() - self.press[0]).manhattanLength() > 8:
            self.drag = self.press[1]
        self.point = event.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, event):
        press, drag, self.press, self.drag = self.press, self.drag, None, None
        if drag is not None:
            to = self.at(event.position())
            if to >= 0 and to != drag:
                self.moved.emit(drag, to)
        elif press:
            self.chosen ^= {press[1]}
            self.picked.emit()
        self.update()

    def mouseDoubleClickEvent(self, event):
        i = self.at(event.position())
        if i >= 0:
            self.chosen.discard(i)
            self.opened.emit(i)

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def sheet(self, p, i, box, lifted=False):
        picture = self.viewer.thumbs.item(i).data(Qt.UserRole)
        room = QRectF(box.x() + 17, box.y() + 8, box.width() - 34, box.height() - 40)
        wide, high = (picture.width(), picture.height()) if picture is not None else (100, 141)
        k = min(room.width() / wide, room.height() / high)
        paper = QRectF(room.center().x() - wide * k / 2, room.center().y() - high * k / 2,
                       wide * k, high * k)
        if i == self.over or lifted:
            paper.translate(0, -3)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((5, 6), (3, 9), (1, 14)):
            p.setBrush(QColor(29, 20, 10, alpha))
            p.drawRoundedRect(paper.adjusted(-grow, -grow + 3, grow, grow + 3), 5 + grow, 5 + grow)
        p.fillRect(paper, QColor("#FFFFFF"))
        if picture is not None:
            p.drawImage(paper, picture)
        on = i in self.chosen
        if on or lifted:
            p.setPen(QPen(QColor(T["ac"]), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(paper.adjusted(-3, -3, 3, 3), 7, 7)
        marks = self.viewer.marks()
        if len(set(marks)) > 1 and i < len(marks):
            p.setPen(QPen(QColor(T["card"]), 2))
            p.setBrush(QColor(COLOURS[marks[i] % len(COLOURS)]))
            p.drawEllipse(paper.topLeft() + QPointF(1, 1), 6, 6)
        p.setFont(font(11, on))
        p.setPen(QColor(T["ac" if on else "mu"]))
        p.drawText(QRectF(box.x(), box.bottom() - 26, box.width(), 18), Qt.AlignCenter, str(i + 1))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform
                         | QPainter.TextAntialiasing)
        shown = QRectF(event.rect()).adjusted(0, -CELL_H, 0, CELL_H)
        for i in range(self.count()):
            box = self.cell(i)
            if i != self.drag and box.intersects(shown):
                self.sheet(p, i, box)
        if self.drag is not None:
            to = self.at(QPointF(self.point))
            if to >= 0 and to != self.drag:
                box = self.cell(to)
                x = box.right() - 3 if to > self.drag else box.left() + 3
                p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(x, box.top() + 14), QPointF(x, box.bottom() - 36))
            box = self.cell(self.drag)
            box.moveCenter(QPointF(self.point))
            p.setOpacity(.92)
            self.sheet(p, self.drag, box, True)


class Files(QWidget):
    """Плашки исходных файлов: цвет, имя и сколько из него листов."""

    def __init__(self, viewer):
        super().__init__(viewer)
        self.viewer = viewer

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        marks = self.viewer.marks()
        used = [(n, name, marks.count(n)) for n, name in enumerate(self.viewer.names())
                if n in marks]
        if not used:
            return
        most = (self.width() - 8 * (len(used) - 1)) / len(used)
        x = 0
        for n, name, count in used:
            p.setFont(font(12))
            note = f"{count} стр."
            wide = min(most, p.fontMetrics().horizontalAdvance(name) + 110)
            box = QRectF(x + 2, 2, wide - 4, self.height() - 8)
            card(p, box, 14)
            tone = QColor(COLOURS[n % len(COLOURS)])
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(box.x() + 7, box.center().y() - 13, 22, 26), 6, 6)
            p.setPen(QPen(QColor("#fff"), 1.6, Qt.SolidLine, Qt.RoundCap))
            for dy in (-4, 1, 6):
                p.drawLine(QPointF(box.x() + 13, box.center().y() + dy - 1),
                           QPointF(box.x() + 23, box.center().y() + dy - 1))
            if box.width() > 90:
                room = box.width() - 38 - 54
                p.setPen(QColor(T["fg"]))
                p.drawText(QRectF(box.x() + 37, box.y(), room, box.height()), Qt.AlignVCenter,
                           p.fontMetrics().elidedText(name, Qt.ElideMiddle, int(room)))
                p.setFont(font(11, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(box.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, note)
            x += wide + 8


class Empty(QWidget):
    """Пока ничего не открыто: стеклянный лист и что здесь можно."""
    wanted = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, _):
        self.wanted.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform
                         | QPainter.TextAntialiasing)
        middle, top = self.width() / 2, max((self.height() - 300) / 2, 0)
        p.drawImage(QRectF(middle - 85, top, 170, 170), glass("PDF", "img", True, False))
        p.setFont(font(22))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, top + 178, self.width(), 34), Qt.AlignCenter, "Брось сюда PDF")
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, top + 214, self.width(), 20), Qt.AlignCenter,
                   "один — читать и править, несколько — соединить")
        p.setFont(font(11))
        names = ("Читать", "Разделить", "Соединить", "Порядок")
        wide = [p.fontMetrics().horizontalAdvance(n) + 26 for n in names]
        x = middle - (sum(wide) + 18) / 2
        for name, w in zip(names, wide):
            pill = QRectF(x, top + 252, w, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(pill, 12, 12)
            p.setPen(QColor(T["mu"]))
            p.drawText(pill, Qt.AlignCenter, name)
            x += w + 6
