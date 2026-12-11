"""Экран скачанного файла: обложка, «Скачано» и капсула действий внизу."""

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from .depth import icon_path
from .island import glyph
from .loader import card
from .nod import Nod
from .parts import font
from .widgets import T, animate

HEAVY = 100 * 1048576  # с этого веса «Сжать» предлагается настойчиво
LINES = {
    "play": [[(8, 5), (19, 12), (8, 19), (8, 5)]],
    "folder": [[(3, 8), (3, 18), (21, 18), (21, 8), (12, 8), (10, 5), (4, 5), (3, 8)]],
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "check": [[(5, 13), (10, 18), (19, 7)]],
    "share": [[(12, 15), (12, 4)], [(8, 8), (12, 4), (16, 8)], [(5, 13), (5, 20), (19, 20), (19, 13)]],
}


def weight_parts(size):
    """(число, единица) для крупного веса."""
    if size >= 1073741824:
        return f"{size / 1073741824:.1f}".replace(".", ","), "ГБ"
    if size >= 1048576:
        value = size / 1048576
        return (f"{value:.1f}".replace(".", ",") if value < 10 else f"{value:.0f}"), "МБ"
    return f"{max(size // 1024, 1)}", "КБ"


def draw_icon(p, kind, center, size, color):
    if kind == "pack":
        return glyph(p, kind, center, size, color, 2.1)
    p.save()
    p.translate(center)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setPen(QPen(color, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color if kind == "play" else Qt.NoBrush)
    if kind not in LINES:  # значок из общего набора
        p.drawPath(icon_path(kind))
    for line in LINES.get(kind, ()):
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(*point)
        p.drawPath(path)
    p.restore()


def _elide(p, text, width):
    return QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, width)


class Tile(QAbstractButton):
    """Кнопка капсулы. kind: ink — главная с подписью, soft — значок, hot — «сжать стоит»."""

    def __init__(self, parent, icon, title, note="", kind="soft"):
        super().__init__(parent)
        self.icon_name, self.note, self.kind = icon, note, kind
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setText(title)
        self.t = 1.0
        self.keyed = False
        self.nod = Nod(self)  # значок кивает под курсором

    def setText(self, text):
        super().setText(text)
        self.setAccessibleName(text)
        self.hint()

    def hint(self):
        words = [self.text(), self.note] if self.kind != "ink" else [self.note]
        self.setToolTip(": ".join(x for x in words if x))

    def enterEvent(self, event):
        self.nod.start()
        super().enterEvent(event)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def width_wanted(self):
        if self.kind != "ink":
            return 44
        return int(QFontMetricsF(font(14)).horizontalAdvance(self.text()) + 66)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.t)
        hover = self.underMouse() and self.isEnabled()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = rect.height() / 2
        main = self.kind == "ink"
        p.setPen(QPen(QColor(T["ac"]), 1.6) if self.kind == "hot" else Qt.NoPen)
        if main:
            p.setBrush(QColor(T["fg"]))
        else:
            p.setBrush(QColor(T["soft"]) if hover else Qt.NoBrush)
        p.drawRoundedRect(rect, radius, radius)
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["ac"]), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), radius - 2, radius - 2)
        ink = QColor(T["bg" if main else "fg"])
        center = QPointF(rect.center().x(), rect.center().y() + self.nod.lift(3))
        if not main:
            return draw_icon(p, self.icon_name, center, 20, ink)
        p.setFont(font(14))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = rect.center().x() - (wide + 27) / 2
        draw_icon(p, self.icon_name, QPointF(x + 8, center.y()), 18, ink)
        p.setPen(ink)
        p.drawText(QRectF(x + 27, rect.top(), wide + 4, rect.height()), Qt.AlignVCenter,
                   self.text())


class Receipt(QWidget):
    open_ = Signal()
    folder = Signal()
    squeeze = Signal()
    new = Signal()
    other = Signal()
    send = Signal()
    guessed = Signal(object, int)  # (набор файлов, примерный вес после сжатия)

    BELOW = 76  # под обложкой: «Скачано» и подробности
    DOCK = 86   # капсула действий внизу окна

    def __init__(self, parent):
        super().__init__(parent)
        self.title = self.meta = self.where = ""
        self.size_, self.thumb, self.key = 0, QPixmap(), None
        self.t, self.anim = 1.0, None
        self.new_tile = Tile(self, "plus", "Новая ссылка", kind="ink")
        self.open_tile = Tile(self, "play", "Открыть", "посмотреть файл")
        self.folder_tile = Tile(self, "folder", "В папке", "показать, где лежит")
        self.zip_tile = Tile(self, "pack", "Сжать", "открыть в компрессоре")
        self.drop_tile = Tile(self, "share", "LOVI Drop", "передать на другое устройство")
        self.other_tile = Tile(self, "refresh", "Другое качество")
        for tile, signal in ((self.open_tile, self.open_), (self.folder_tile, self.folder),
                             (self.zip_tile, self.squeeze), (self.new_tile, self.new),
                             (self.drop_tile, self.send), (self.other_tile, self.other)):
            tile.clicked.connect(signal.emit)
        self.dock, self.cut_at = QRectF(), 0
        self.can_zip = False
        self.hide()

    def show_file(self, key, title, meta, where, size, thumb, can_zip):
        """Показывает итог; тот же самый файл заново не «въезжает»."""
        fresh = key != self.key or self.isHidden()
        self.key, self.title, self.meta, self.where = key, title, meta, where
        self.size_, self.thumb, self.can_zip = size, thumb, can_zip
        self.zip_tile.setVisible(can_zip)
        if fresh:
            self.zip_tile.kind = "hot" if size >= HEAVY else "soft"
            self.zip_tile.setText("Сжать")
            self.zip_tile.note = "открыть в компрессоре"
            self.zip_tile.hint()
        self.show()
        self.raise_()
        self.arrange()
        if fresh:
            self.enter()
        self.update()
        return fresh

    def estimate(self, key, size):
        if key == self.key and 0 < size < self.size_ * .85:
            number, unit = weight_parts(size)
            self.zip_tile.note = f"примерно до {number} {unit}, оригинал останется"
            self.zip_tile.setText(f"Сжать до ≈ {number} {unit}")
            self.arrange()

    def set_thumb(self, pix):
        """Обложка могла догрузиться уже после того, как экран показан."""
        self.thumb = pix
        self.arrange()
        self.update()

    def enter(self):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:  # прошлая уже доиграла и удалена
                pass
        self.step(0.0)
        self.anim = animate(self, 0.0, 1.0, 760, self.step, QEasingCurve.Linear)

    def step(self, value):
        self.t = value
        order = (self.new_tile, self.open_tile, self.folder_tile, self.zip_tile, self.drop_tile,
                 self.other_tile)
        for i, tile in enumerate(order):
            tile.t = min(max((value - .15 - i * .06) / .45, 0.0), 1.0)
            tile.update()
        self.update()

    def picture_rect(self):
        """Обложка в своих пропорциях по центру над капсулой."""
        room_w = min(520.0, self.width() - 40.0)
        room_h = max(120.0, min(300.0, self.height() - self.BELOW - self.DOCK - 12.0))
        ratio = (self.thumb.width() / self.thumb.height()) if not self.thumb.isNull() else 16 / 9
        ratio = max(ratio, .56)
        width = min(room_w, room_h * ratio)
        height = min(room_h, width / ratio) if width < room_w else min(room_h, room_w / ratio)
        top = max(4.0, (self.height() - self.DOCK - height - self.BELOW) / 2)
        return QRectF(round((self.width() - width) / 2), round(top), round(width), round(height))

    def arrange(self):
        first = [self.new_tile, self.open_tile, self.folder_tile]
        second = ([self.zip_tile] if self.can_zip else []) + [self.drop_tile, self.other_tile]
        wide = sum(t.width_wanted() for t in first + second) + 4 * (len(first + second) - 1) + 13
        x = (self.width() - wide) // 2
        top = self.height() - self.DOCK + 16
        self.dock = QRectF(x - 8, top - 8, wide + 16, 60)
        for group in (first, second):
            for tile in group:
                tile.setGeometry(x, top, tile.width_wanted(), 44)
                x += tile.width_wanted() + 4
            if group is first:
                self.cut_at = x + 4
                x += 13

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        k = min(self.t / .45, 1.0)
        k = 1 - (1 - k) ** 3
        p.setOpacity(k)
        spot = self.picture_rect()
        shape = QPainterPath()
        shape.addRoundedRect(spot, 28, 28)
        p.save()
        p.setClipPath(shape)
        p.fillRect(spot, QColor(T["soft"]))
        if not self.thumb.isNull():
            scale = max(spot.width() / self.thumb.width(), spot.height() / self.thumb.height())
            wide, high = spot.width() / scale, spot.height() / scale
            p.drawPixmap(spot, self.thumb, QRectF((self.thumb.width() - wide) / 2,
                                                  (self.thumb.height() - high) / 2, wide, high))
        p.restore()
        shift = 12 * (1 - k)
        top = spot.bottom() + 16 + shift
        head = font(20)
        p.setFont(head)
        wide = QFontMetricsF(head).horizontalAdvance("Скачано")
        x = (self.width() - wide - 36) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"]))
        p.drawEllipse(QRectF(x, top + 2, 26, 26))
        draw_icon(p, "check", QPointF(x + 13, top + 15), 15, QColor("#FFFFFF"))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(x + 36, top, wide + 4, 30), Qt.AlignVCenter, "Скачано")
        line = QRectF(20, top + 34, self.width() - 40, 20)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        below = " · ".join(x for x in (self.title, self.meta, self.where) if x)
        p.drawText(line, Qt.AlignCenter, _elide(p, below, line.width()))
        card(p, self.dock, self.dock.height() / 2)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawLine(QPointF(self.cut_at + .5, self.dock.center().y() - 11),
                   QPointF(self.cut_at + .5, self.dock.center().y() + 11))
        self.paint_badge(p, spot)

    def paint_badge(self, p, spot):
        """Зелёная капсула с весом выпрыгивает в углу обложки."""
        number, unit = weight_parts(self.size_)
        words = f"{number} {unit}"
        p.setFont(font(13))
        wide = QFontMetricsF(p.font()).horizontalAdvance(words)
        pill = QRectF(spot.right() - wide - 60, spot.bottom() - 46, wide + 46, 32)
        pop = min(max((self.t - .35) / .4, 0.0), 1.0)
        p.save()
        p.translate(pill.center())
        grow = .6 + .4 * pop + .12 * 4 * pop * (1 - pop)
        p.scale(grow, grow)
        p.translate(-pill.center())
        p.setOpacity(pop)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"]))
        p.drawRoundedRect(pill, 16, 16)
        ink = QColor("#FFFFFF" if QColor(T["bg"]).lightness() > 128 else "#07251A")
        draw_icon(p, "check", QPointF(pill.left() + 19, pill.center().y()), 15, ink)
        p.setPen(ink)
        p.drawText(pill.adjusted(32, 0, 0, 0), Qt.AlignVCenter, words)
        p.restore()
