"""LOVI CDR: лента листов слева, чип состояния над листом, нижняя строка с масштабом."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..editor.controls import IconButton
from ..parts import font
from ..voiceparts import cool, fill, pick
from ..widgets import T, label

GOOD, WARM, BAD = QColor("#2fae76"), QColor("#e0a021"), QColor("#e2574c")


class Desk(QWidget):
    """Стол под листом: скруглённая заливка, на ней лежит холст."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)


class Chip(QWidget):
    """Состояние вида: точка цвета, название, пояснение. Пока готовится вектор, точка мигает."""
    H = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kind, self.title, self.sub, self.phase = "", "", "", 0.0
        self.beat = QTimer(self)
        self.beat.setInterval(60)
        self.beat.timeout.connect(self.tick)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedHeight(self.H)
        self.hide()

    def show_state(self, kind, title, sub=""):
        self.kind, self.title, self.sub = kind, title, sub
        wide = self.fontMetrics().horizontalAdvance(title) + (
            self.fontMetrics().horizontalAdvance("· " + sub) + 8 if sub else 0)
        self.setFixedWidth(wide + 46)
        self.setVisible(bool(title))
        self.beat.start() if kind == "wait" else self.beat.stop()
        self.update()

    def tick(self):
        self.phase = (self.phase + .06) % 1.0
        self.update()

    def color(self):
        return {"ok": GOOD, "busy": WARM, "bad": BAD,
                "wait": QColor(T["ac"])}.get(self.kind, QColor(T["mu"]))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        back = QColor(T["card"])
        back.setAlphaF(.9)
        p.setBrush(back)
        edge = QColor(T["line"])
        p.setPen(edge)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.H / 2, self.H / 2)
        dot = self.color()
        if self.kind == "wait":
            dot.setAlphaF(1 - .7 * abs(2 * self.phase - 1))
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QRectF(13, self.H / 2 - 4, 8, 8))
        f = font(12, True)
        p.setFont(f)
        p.setPen(QColor(T["fg"]))
        x = 28
        width = self.fontMetrics().horizontalAdvance(self.title) + 6
        p.drawText(QRectF(x, 0, width + 20, self.H), Qt.AlignVCenter | Qt.AlignLeft, self.title)
        if self.sub:
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(x + width, 0, self.width() - x - width, self.H),
                       Qt.AlignVCenter | Qt.AlignLeft, "· " + self.sub)


class Rail(QWidget):
    """Лента листов: превью с подписью, выбранный — тонкий контур."""
    picked = Signal(int)
    WIDE, GAP, CAP = 112, 10, 18

    def __init__(self):
        super().__init__()
        self.pages, self.current, self.shift = [], 0, 0
        self.setFixedWidth(self.WIDE)
        self.setCursor(Qt.PointingHandCursor)

    def use(self, pages, current=0):
        self.pages, self.current, self.shift = list(pages), current, 0
        self.update()

    def set_image(self, number, image):
        if 0 <= number < len(self.pages):
            self.pages[number] = image
            self.update()

    def cell(self, number):
        """Высота карточки: пропорция листа, но не выше 120."""
        image = self.pages[number] if number < len(self.pages) else None
        if image is None or image.isNull():
            return 70
        return min(120, max(48, round(78 * image.height() / image.width()))) + self.CAP + 12

    def spot(self, number):
        top = 2 - self.shift
        for i in range(number):
            top += self.cell(i) + self.GAP
        return QRectF(10, top, self.WIDE - 20, self.cell(number))

    def total(self):
        return sum(self.cell(i) + self.GAP for i in range(len(self.pages)))

    def wheelEvent(self, event):
        room = max(0, self.total() - self.height() + 4)
        self.shift = max(0, min(room, self.shift - event.angleDelta().y() // 2))
        self.update()

    def mousePressEvent(self, event):
        for i in range(len(self.pages)):
            if self.spot(i).contains(event.position()):
                self.current = i
                self.update()
                self.picked.emit(i)
                return

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        for i, image in enumerate(self.pages):
            box = self.spot(i)
            if box.bottom() < 0 or box.top() > self.height():
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 12, 12)
            if i == self.current:
                p.setBrush(Qt.NoBrush)
                p.setPen(pick())
                p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), 12, 12)
            area = QRectF(box.left() + 7, box.top() + 7, box.width() - 14, box.height() - self.CAP - 12)
            if image is not None and not image.isNull():
                path = QPainterPath()
                path.addRoundedRect(area, 4, 4)
                p.save()
                p.setClipPath(path)
                p.fillRect(area, QColor("white"))
                p.drawImage(area, image)
                p.restore()
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(fill())
                p.drawRoundedRect(area, 4, 4)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(10, False))
            p.drawText(QRectF(box.left(), box.bottom() - self.CAP - 2, box.width(), self.CAP),
                       Qt.AlignCenter, f"Лист {i + 1}")


class Bar(QWidget):
    """Нижняя строка: слева сведения, справа масштаб и кнопки вида."""

    def __init__(self, zoom_out, zoom_in, fit, turn, extra=None):
        super().__init__()
        self.setFixedHeight(40)
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 2, 0, 0)
        row.setSpacing(2)
        self.info = label("", "muted")
        self.info.setMinimumWidth(40)
        row.addWidget(self.info, 1)
        if extra is not None:
            row.addWidget(extra)
            row.addSpacing(6)
        self.percent = label("100%", "muted")
        self.percent.setAlignment(Qt.AlignCenter)
        self.percent.setFixedWidth(52)
        row.addWidget(IconButton("zoom_out", "Дальше", "−", zoom_out, still=True))
        row.addWidget(self.percent)
        row.addWidget(IconButton("zoom_in", "Ближе", "+", zoom_in, still=True))
        row.addWidget(IconButton("fit", "Вписать", "0", fit, still=True))
        row.addWidget(IconButton("turn", "Повернуть", "R", turn, still=True))


def thumb(image, side=220):
    """Лист для ленты: уменьшенная копия, чтобы не держать мегапиксели."""
    if image is None or image.isNull():
        return QImage()
    return image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
