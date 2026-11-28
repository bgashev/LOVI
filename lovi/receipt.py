"""«Витрина»: экран скачанного файла. Обложка по центру, под ней три кнопки."""

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from .island import glyph
from .nod import Nod
from .parts import font
from .widgets import T, animate

HEAVY = 100 * 1048576  # с этого веса «Сжать» предлагается настойчиво
LINES = {
    "play": [[(8, 5), (19, 12), (8, 19), (8, 5)]],
    "folder": [[(3, 8), (3, 18), (21, 18), (21, 8), (12, 8), (10, 5), (4, 5), (3, 8)]],
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "check": [[(5, 13), (10, 18), (19, 7)]],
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
    if kind in ("pack", "down"):
        return glyph(p, kind, center, size, color, 2.1)
    p.save()
    p.translate(center)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setPen(QPen(color, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color if kind == "play" else Qt.NoBrush)
    for line in LINES[kind]:
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(*point)
        p.drawPath(path)
    p.restore()


def _elide(p, text, width):
    return QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, width)


class Tile(QAbstractButton):
    """Кнопка действия. kind: main — главная, soft, hot — «сжать стоит», line — просто подпись."""

    def __init__(self, parent, icon, title, note="", kind="soft"):
        super().__init__(parent)
        self.icon_name, self.note, self.kind = icon, note, kind
        self.setText(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(note)
        self.t = 1.0
        self.keyed = False
        self.nod = Nod(self)  # значок кивает под курсором

    def enterEvent(self, event):
        self.nod.start()
        super().enterEvent(event)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def width_wanted(self):
        wide = QFontMetricsF(font(14)).horizontalAdvance(self.text())
        return int(wide + (28 if self.kind == "line" else 74))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.t)
        hover = self.underMouse() and self.isEnabled()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = rect.height() / 2
        focus = self.hasFocus() and self.keyed
        p.setFont(font(14 if self.kind != "line" else 13))
        if self.kind == "line":
            p.setPen(QColor(T["fg" if hover or focus else "mu"]))
            p.drawText(rect, Qt.AlignCenter, self.text())
            return
        main = self.kind == "main"
        fill = ("ac2" if hover else "ac") if main else ("line" if hover else "soft")
        p.setPen(QPen(QColor(T["ac"]), 1.4) if self.kind == "hot" else Qt.NoPen)
        p.setBrush(QColor(T[fill]))
        p.drawRoundedRect(rect, radius, radius)
        if focus:
            p.setPen(QPen(QColor(T["fg"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), radius - 2, radius - 2)
        ink = QColor(T["on" if main else "fg"])
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = rect.center().x() - (wide + 27) / 2
        draw_icon(p, self.icon_name, QPointF(x + 8, rect.center().y() + self.nod.lift(3)), 18, ink)
        p.setPen(ink)
        p.drawText(QRectF(x + 27, rect.top(), wide + 4, rect.height()), Qt.AlignVCenter,
                   self.text())


class Receipt(QWidget):
    open_ = Signal()
    folder = Signal()
    squeeze = Signal()
    new = Signal()
    other = Signal()
    guessed = Signal(object, int)  # (набор файлов, примерный вес после сжатия)

    BELOW = 176  # всё, что стоит под обложкой: название, подробности, кнопки, ссылки

    def __init__(self, parent):
        super().__init__(parent)
        self.title = self.meta = self.where = ""
        self.size_, self.thumb, self.key = 0, QPixmap(), None
        self.t, self.anim = 1.0, None
        self.open_tile = Tile(self, "play", "Открыть", "посмотреть файл", "main")
        self.folder_tile = Tile(self, "folder", "В папке", "показать, где лежит")
        self.zip_tile = Tile(self, "pack", "Сжать", "открыть в компрессоре")
        self.other_tile = Tile(self, "down", "Другое качество", kind="line")
        self.new_tile = Tile(self, "plus", "Новая ссылка", kind="line")
        for tile, signal in ((self.open_tile, self.open_), (self.folder_tile, self.folder),
                             (self.zip_tile, self.squeeze), (self.new_tile, self.new),
                             (self.other_tile, self.other)):
            tile.clicked.connect(signal.emit)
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
            self.zip_tile.setToolTip(self.zip_tile.note)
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
            self.zip_tile.setToolTip(self.zip_tile.note)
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
        order = (self.open_tile, self.folder_tile, self.zip_tile, self.other_tile, self.new_tile)
        for i, tile in enumerate(order):
            tile.t = min(max((value - .15 - i * .08) / .45, 0.0), 1.0)
            tile.update()
        self.update()

    def picture_rect(self):
        """Обложка в своих пропорциях по центру; вместе с низом стоит посередине экрана."""
        room_w = min(520.0, self.width() - 40.0)
        room_h = max(120.0, min(288.0, self.height() - self.BELOW - 8.0))
        ratio = (self.thumb.width() / self.thumb.height()) if not self.thumb.isNull() else 16 / 9
        ratio = max(ratio, .56)
        width = min(room_w, room_h * ratio)
        height = min(room_h, width / ratio) if width < room_w else min(room_h, room_w / ratio)
        top = max(4.0, (self.height() - height - self.BELOW) / 2)
        return QRectF(round((self.width() - width) / 2), round(top), round(width), round(height))

    def arrange(self):
        base = int(self.picture_rect().bottom()) + 70
        row = [self.open_tile, self.folder_tile] + ([self.zip_tile] if self.can_zip else [])
        sizes = [max(220, self.open_tile.width_wanted())]
        sizes += [max(130, tile.width_wanted()) for tile in row[1:]]
        x = (self.width() - sum(sizes) - 8 * (len(row) - 1)) // 2
        for tile, width in zip(row, sizes):
            tile.setGeometry(x, base, width, 52)
            x += width + 8
        links = (self.other_tile, self.new_tile)
        x = (self.width() - sum(t.width_wanted() for t in links) - 18) // 2
        for tile in links:
            tile.setGeometry(x, base + 66, tile.width_wanted(), 32)
            x += tile.width_wanted() + 18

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
        # точки «·» между двумя ссылками внизу
        p.setPen(QColor(T["mu"]))
        p.setFont(font(13))
        link = self.other_tile.geometry()
        p.drawText(QRectF(link.right() + 1, link.top(), 18, link.height()), Qt.AlignCenter, "·")
        shift = 12 * (1 - k)
        line = QRectF(20, spot.bottom() + 14 + shift, self.width() - 40, 26)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(18))
        p.drawText(line, Qt.AlignCenter, _elide(p, self.title, line.width()))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        below = " · ".join(x for x in (self.meta, self.where) if x)
        p.drawText(line.translated(0, 25), Qt.AlignCenter, _elide(p, below, line.width()))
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
