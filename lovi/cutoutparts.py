"""«Удалить фон» в новом виде: плашка фото с линзой «до и после», слои справа и «Сияние».

Сияние: пока нейросеть думает, по краю фото переливается цветная кромка; когда маска готова,
свет стягивается на контур предмета, старый фон растворяется, по предмету пробегает блик."""
import math
import time

from PySide6.QtCore import QByteArray, QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QRadialGradient, QColor, QConicalGradient, QFont, QFontMetricsF, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import voiceparts
from .glide import LONG, Glide
from .parts import ActButton, font
from .showcase import glass_lens
from .toolparts import Compare, Swatches, blend, painter
from .voiceparts import Empty, Segments, badge, cool, fill, pick
from .widgets import T, animate

ICONS = {
    'shield': '<path d="M12 3.5l7 2.6v5.4c0 4.4-2.9 7.6-7 9-4.1-1.4-7-4.6-7-9V6.1z"/><path d="M8.8 12l2.2 2.2 4.2-4.4"/>',
    'image': '<rect x="3.5" y="4.5" width="17" height="15" rx="3.5"/><circle cx="9" cy="10" r="1.8"/><path d="M20.5 16l-4.5-4.5L7 20"/>',
    'edge': '<rect x="4.5" y="4.5" width="15" height="15" rx="4.5"/><rect x="8.5" y="8.5" width="7" height="7" rx="2" stroke-dasharray="2 2.4"/>',
    'soft': '<path d="M12 3.5c3.6 4.2 6 7.4 6 10.4a6 6 0 0 1-12 0c0-3 2.4-6.2 6-10.4z"/>',
    'halo': '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    'brush': '<path d="M14.5 4.5l5 5L11 18l-5-5z"/><path d="M6 13c-2 0-3 1.6-3 3.4V20h3.6C8.4 20 10 19 10 17"/>',
    'plus': '<path d="M12 5v14M5 12h14"/>',
    'folder': '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    'chev': '<path d="M7 10l5 5 5-5"/>',
    'arrowr': '<path d="M5 12h14M13 6l6 6-6 6"/>',
    'left': '<path d="M15 6l-6 6 6 6"/>',
    'right': '<path d="M9 6l6 6-6 6"/>',
    'undo': '<path d="M9 6L4.5 10.5 9 15"/><path d="M5 10.5h9.5a5 5 0 0 1 0 10H12"/>',
    'reset': '<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3"/><path d="M4.5 4.5v4h4"/>',
    'dot': '<circle cx="12" cy="12" r="7"/>',
    'magnet': '<path d="M6 4v8a6 6 0 0 0 12 0V4"/><path d="M6 8h4M14 8h4"/>',
    'spark': '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M18.5 15.5l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
    'eraser': '<path d="M8.5 19.5h11"/><path d="M4.8 14.3l8.9-8.9a2 2 0 0 1 2.8 0l2.2 2.2a2 2 0 0 1 0 2.8l-8 8H9z"/><path d="M9.5 9.5l5 5"/>',
    'restore': '<circle cx="12" cy="12" r="8"/><path d="M12 8.5v7M8.5 12h7"/>',
    'layers': '<path d="M12 4l8.5 4.5L12 13 3.5 8.5z"/><path d="M3.5 12.5L12 17l8.5-4.5"/><path d="M3.5 16.5L12 21l8.5-4.5"/>',
    'eye': '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    'check': '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    'wand': '<path d="M4 20L15 9l2 2L6 22z" transform="translate(0 -2)"/><path d="M17 3v2.5M20.5 6.5H18M19.6 3.9l-1.4 1.4M13 3.5v1.5M21 11h-1.5"/>',
    'photo': '<rect x="3.5" y="4.5" width="17" height="15" rx="3.5"/><circle cx="9" cy="10" r="1.8"/><path d="M20.5 16l-4.5-4.5L7 20"/>',
    'conv': '<path d="M5 8h12l-3-3M19 16H7l3 3"/>',
    'zip': '<path d="M7 4h10v16H7z"/><path d="M12 7v1M12 10v1M12 13v1"/>',
    'phone': '<rect x="7" y="3.5" width="10" height="17" rx="2.5"/><path d="M11 17.5h2"/>',
    'person': '<circle cx="12" cy="8" r="3.4"/><path d="M5.5 20c.8-3.6 3.4-5.6 6.5-5.6s5.7 2 6.5 5.6"/>',
    'play': '<path d="M8 5l11 7-11 7z"/>',
    'copy': '<rect x="9" y="9" width="11" height="11" rx="3"/><path d="M15 5H7a3 3 0 0 0-3 3v7"/>',
    'handle': '<path d="M9 7l-5 5 5 5M15 7l5 5-5 5"/>',
}

IRI = ("#ff9f43", "#ff5fa2", "#c34bff", "#6a7dff", "#3ccfe0", "#ff9f43")  # «Сияние»
SPAN = 3.4         # вся анимация, секунд
PAD = 14           # фото внутри плашки
OVERSHOOT = QEasingCurve(QEasingCurve.OutBack)
SWING = QEasingCurve(QEasingCurve.BezierSpline)
SWING.addCubicBezierSegment(QPointF(.6, 0), QPointF(.2, 1), QPointF(1, 1))  # как cubic-bezier(.6,0,.2,1)
BACK_NAMES = ("Прозрачный", "Белый", "Чёрный", "Цвет темы", "Свой цвет", "Своя картинка")


def dark():
    return QColor(T["bg"]).lightness() < 128


def face(size, weight=500):
    item = font(size, False)
    item.setWeight(QFont.Weight(weight))
    return item


def smooth(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# --- значки: те же контуры, что в макете (сетка 24×24, линия 1,9) ---
_icons = {}


def icon_image(name, colour, size, width=1.9):
    key = (name, QColor(colour).name(QColor.HexArgb), size, width)
    if key not in _icons:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{QColor(colour).name()}" stroke-opacity="{QColor(colour).alphaF():.3f}" '
               f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">'
               f'{ICONS[name]}</svg>')
        image = QImage(size * 4, size * 4, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(p)
        p.end()
        if len(_icons) > 300:
            _icons.clear()
        _icons[key] = image
    return _icons[key]


def icon(p, name, rect, colour, width=1.9):
    """Значок name в квадрате rect."""
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(rect, icon_image(name, colour, max(int(round(rect.width())), 8), width))
    p.restore()


def _sign(p, name, rect, colour):
    icon(p, name.partition(":")[2], rect.adjusted(-.75, -.75, .75, .75), colour)


for _name in ("edge", "soft", "halo", "dot", "magnet", "person"):
    voiceparts.EXTRA["cut:" + _name] = _sign   # свои имена: значки других инструментов не меняются


# --- матовое стекло поверх фото ---
def glass_shadow(p, rect, radius):
    """Мягкая тень под стеклом: 0 10px 30px -12px."""
    p.setPen(Qt.NoPen)
    for grow, alpha in ((5, 6), (2, 10), (-2, 16), (-6, 22)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(rect.adjusted(-grow, -grow + 10, grow, grow + 10), radius + grow, radius + grow)


def glass(p, rect, radius, behind=None):
    """Плашка из стекла: размытое то, что под ней, полупрозрачная заливка и светлая кромка."""
    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)
    p.save()
    p.setClipPath(shape)
    if behind is not None and not behind.isNull():
        p.drawImage(rect, behind)
    tint = QColor(T["card"])
    tint.setAlphaF(.62 if behind is not None else .9)
    p.fillRect(rect, tint)
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 41 if dark() else 242), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius - .5, radius - .5)


class Glass(QWidget):
    """Стеклянная деталь на плашке фото. MARGIN — место под тень."""
    MARGIN = 14

    def panel(self):
        m = self.MARGIN
        return QRectF(self.rect()).adjusted(m, m - 6, -m, -m - 6)

    def behind(self):
        stage = self.parentWidget()
        if not hasattr(stage, "backdrop"):
            return None
        return stage.backdrop(QRectF(self.geometry()).translated(0, 0).adjusted(
            self.MARGIN, self.MARGIN - 6, -self.MARGIN, -self.MARGIN - 6))

    def paint_glass(self, p, radius=None):
        rect = self.panel()
        radius = rect.height() / 2 if radius is None else radius
        glass_shadow(p, rect, radius)
        glass(p, rect, radius, self.behind())
        return rect

    def place(self, x, y):
        """Ставит стекло так, чтобы плашка встала в точку (x, y) родителя."""
        self.move(int(x - self.MARGIN), int(y - self.MARGIN + 6))


class Key(QAbstractButton):
    """Кнопка-значок на стекле: включённая лежит на матовой линзе."""

    def __init__(self, name, tip, parent, size=(40, 34), glyph=18):
        super().__init__(parent)
        self.name, self.glyph, self.on = name, glyph, False
        self.setFixedSize(*size)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)

    def set_on(self, on):
        self.on = on
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect())
        if self.on:
            glass_lens(p, rect, rect.height() / 2)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), rect.height() / 2 - 1, rect.height() / 2 - 1)
        ink = QColor(T["fg" if self.on or (self.underMouse() and self.isEnabled()) else "mu"])
        if not self.isEnabled():
            ink.setAlpha(110)
        g = self.glyph
        icon(p, self.name, QRectF((self.width() - g) / 2, (self.height() - g) / 2, g, g), ink)


class Tools(Glass):
    """Капсула справа сверху: разобрать на слои и «зажми — исходник»."""
    layers = Signal()
    hold = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.split = Key("layers", "Разобрать на слои", self)
        self.split.clicked.connect(lambda _=False: self.layers.emit())
        self.eye = Key("eye", "Зажми, чтобы увидеть исходник", self)
        self.eye.pressed.connect(lambda: self.hold.emit(True))
        self.eye.released.connect(lambda: self.hold.emit(False))
        m = self.MARGIN
        self.split.move(m + 4, m - 6 + 4)
        self.eye.move(m + 46, m - 6 + 4)
        self.setFixedSize(90 + 2 * m, 42 + 2 * m)

    def paintEvent(self, _):
        self.paint_glass(painter(self))


class Onward(Glass):
    """Стеклянная «Дальше →»."""
    clicked = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName("Дальше")
        wide = QFontMetricsF(face(13, 600)).horizontalAdvance("Дальше")
        self.setFixedSize(int(16 + wide + 8 + 16 + 14) + 2 * self.MARGIN, 36 + 2 * self.MARGIN)

    def corner(self):
        """Правый нижний угол плашки в координатах родителя."""
        rect = self.panel().translated(self.x(), self.y())
        return rect.right(), rect.bottom()

    def mouseReleaseEvent(self, event):
        if self.panel().contains(event.position()):
            self.clicked.emit()

    def paintEvent(self, _):
        p = painter(self)
        rect = self.paint_glass(p)
        if self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 20 if dark() else 70))
            p.drawRoundedRect(rect, 18, 18)
        p.setFont(face(13, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(rect.adjusted(16, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, "Дальше")
        icon(p, "arrowr", QRectF(rect.right() - 14 - 16, rect.center().y() - 8, 16, 16), T["fg"])


class Film(Glass):
    """Лента фото: ‹ миниатюры › и «1 из 3»."""
    picked = Signal(int)
    LIMIT = 7  # сколько миниатюр видно сразу

    def __init__(self, parent):
        super().__init__(parent)
        self.thumbs, self.done, self.index = [], [], 0
        self.back = Key("left", "Предыдущее фото", self, (30, 30), 18)
        self.ahead = Key("right", "Следующее фото", self, (30, 30), 18)
        self.back.clicked.connect(lambda _=False: self.picked.emit(self.index - 1))
        self.ahead.clicked.connect(lambda _=False: self.picked.emit(self.index + 1))
        self.setCursor(Qt.PointingHandCursor)

    def show_list(self, thumbs, done, index):
        self.thumbs, self.done, self.index = thumbs, done, index
        self.fit()
        self.update()

    def shown_range(self):
        count = len(self.thumbs)
        start = min(max(self.index - self.LIMIT // 2, 0), max(count - self.LIMIT, 0))
        return range(start, min(start + self.LIMIT, count))

    def counter(self):
        return f"{self.index + 1} из {len(self.thumbs)}"

    def fit(self):
        m = self.MARGIN
        many = len(self.thumbs) > 1
        self.back.setVisible(many)
        self.ahead.setVisible(many)
        x = 6
        if many:
            self.back.move(m + x, m - 6 + 6 + 1)
            x += 36
        x += 50 * len(self.shown_range()) - 6
        if many:
            x += 6 + 2 + QFontMetricsF(face(12, 400)).horizontalAdvance(self.counter()) + 6 + 6
            self.ahead.move(int(m + x), m - 6 + 6 + 1)
            x += 30
        self.setFixedSize(int(x + 6) + 2 * m, 45 + 2 * m)

    def cells(self):
        x = self.MARGIN + 6 + (36 if len(self.thumbs) > 1 else 0)
        for i in self.shown_range():
            yield i, QRectF(x, self.MARGIN - 6 + 6, 44, 33)
            x += 50

    def mousePressEvent(self, event):
        for i, cell in self.cells():
            if cell.adjusted(-3, -3, 3, 3).contains(event.position()):
                self.picked.emit(i)

    def paintEvent(self, _):
        p = painter(self)
        rect = self.paint_glass(p)
        last = None
        for i, cell in self.cells():
            shape = QPainterPath()
            shape.addRoundedRect(cell, 9, 9)
            p.save()
            p.setClipPath(shape)
            p.fillRect(cell, QColor(T["soft"]))
            pix = self.thumbs[i]
            if pix is not None and not pix.isNull():
                k = max(cell.width() / pix.width(), cell.height() / pix.height())
                w, h = pix.width() * k, pix.height() * k
                p.drawPixmap(QRectF(cell.center().x() - w / 2, cell.center().y() - h / 2, w, h), pix,
                             QRectF(pix.rect()))
            p.restore()
            if i == self.index:
                p.setBrush(Qt.NoBrush)
                p.setPen(pick(1.5))
                p.drawRoundedRect(cell.adjusted(-3, -3, 3, 3), 12, 12)
            if i < len(self.done) and self.done[i]:
                spot = QRectF(cell.right() - 12, cell.bottom() - 12, 16, 16)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ok"]))
                p.drawEllipse(spot)
                icon(p, "check", spot.adjusted(3, 3, -3, -3), "#FFFFFF", 2.6)
            last = cell
        if len(self.thumbs) > 1 and last is not None:
            p.setFont(face(12, 400))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(last.right() + 6 + 2, rect.top(), 200, rect.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.counter())


class Menu(QWidget):
    """Стеклянное меню: значок и слово в каждой строке."""
    picked = Signal(str)
    ROW = 36

    def __init__(self, rows, parent):
        super().__init__(parent)
        self.rows, self.hot = list(rows), -1  # (ключ, значок, слово)
        self.closed_at = 0.0
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        widest = max(QFontMetricsF(face(13, 400)).horizontalAdvance(text) for _, _, text in self.rows)
        self.setFixedSize(max(int(widest) + 12 + 17 + 10 + 12 + 12 + 24, 200 + 24),
                          self.ROW * len(self.rows) + 12 + 24)
        self.hide()

    def hideEvent(self, event):
        self.closed_at = time.monotonic()
        super().hideEvent(event)

    def toggle(self, right, y, up=False):
        if self.isVisible():
            return self.hide()
        if time.monotonic() - self.closed_at < .25:   # этим же нажатием его и закрыли
            return
        top = y - self.height() + 18 if up else y - 6
        left = max(right - self.width() + 12, 8)
        self.move(left, top)
        self.show()
        self.raise_()
        shift = -10.0 if up else 10.0
        animate(self, shift, 0.0, 260, lambda v: self.move(left, int(top + v)))

    def row_at(self, point):
        i = int((point.y() - 12) // self.ROW)
        return i if 0 <= i < len(self.rows) and 12 <= point.x() <= self.width() - 12 else -1

    def mouseMoveEvent(self, event):
        hot = self.row_at(event.position())
        if hot != self.hot:
            self.hot = hot
            self.update()

    def leaveEvent(self, _):
        self.hot = -1
        self.update()

    def mouseReleaseEvent(self, event):
        i = self.row_at(event.position())
        if i >= 0:
            self.hide()
            self.picked.emit(self.rows[i][0])

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(12, 6, -12, -18)
        glass_shadow(p, rect, 18)
        glass(p, rect, 18)
        p.setFont(face(13, 400))
        for i, (_, glyph, text) in enumerate(self.rows):
            row = QRectF(rect.left() + 6, rect.top() + 6 + i * self.ROW, rect.width() - 12, self.ROW)
            if i == self.hot:
                p.setPen(Qt.NoPen)
                p.setBrush(fill())
                p.drawRoundedRect(row, 12, 12)
            icon(p, glyph, QRectF(row.left() + 12, row.center().y() - 8.5, 17, 17), T["fg"])
            p.setPen(QColor(T["fg"]))
            p.drawText(row.adjusted(12 + 17 + 10, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, text)


# --- свечение «Сияния» ---
def _alpha8(image):
    """Картинка Pillow «L» → QImage Alpha8."""
    data = image.tobytes()
    return QImage(data, image.width, image.height, image.width, QImage.Format_Alpha8).copy()


def glow_masks(shape, width):
    """Три слоя света вдоль края фигуры shape (Pillow «L», 255 внутри): широкий размытый,
    средний и тонкий, как три штриха с размытием в макете. width — толщина в точках."""
    from PIL import ImageFilter
    out = []
    for wide, blur, weight in ((3.2, 1.7, .5), (1.5, .55, .8), (.42, 0, 1.0)):
        soft = shape.filter(ImageFilter.GaussianBlur(max(width * wide / 3, .6)))
        band = soft.point(lambda v: 255 - abs(2 * v - 255))   # полоса на самом краю
        if blur:
            band = band.filter(ImageFilter.GaussianBlur(width * blur))
        top = band.getextrema()[1]
        if top:
            band = band.point(lambda v, k=255 / top: min(int(v * k), 255))
        out.append((_alpha8(band), weight))
    return out


def tinted(mask, angle, centre):
    """Слой света: переливающийся конический градиент по маске."""
    image = QImage(mask.size(), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    wheel = QConicalGradient(centre, angle)
    for i, colour in enumerate(IRI):
        wheel.setColorAt(i / (len(IRI) - 1), QColor(colour))
    p.fillRect(image.rect(), wheel)
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    p.drawImage(0, 0, mask)
    p.end()
    return image


# --- плашка фото ---
class Stage(Compare):
    """Плашка с фото: «до и после» с линзой, Сияние, разбор на слои и стекло поверх."""
    touched = Signal()
    bare = False                     # без плашки: снимок лежит прямо на странице, как в редакторе
    veiled = False                   # фото сейчас показывает сканер: своё не рисуем

    def __init__(self, parent):
        super().__init__(parent)
        self.cut = 1.0
        self.held_before = False
        self.frame = None            # кадр целиком: из него стекло берёт размытый фон
        self.blur_cache = {}
        self.glow = None             # маски Сияния вдоль предмета и их центр
        self.edge_glow = None        # (размер, маски) вдоль кромки фото
        self.explode, self.exploding, self.ex_anim = 0.0, False, None
        self.back_fill = None        # для слоя «Новый фон»: цвет, картинка или шахматка
        self.cut_out = None          # для слоя «Объект»: предмет без фона
        self.setCursor(Qt.ArrowCursor)

    # где фото
    def inner(self):
        pad = 1 if self.bare else PAD
        return QRectF(self.rect()).adjusted(pad, pad, -pad, -pad)

    def fitted(self):
        area = self.inner()
        if self.before is None or self.before.isNull():
            return area
        k = min(area.width() / self.before.width(), area.height() / self.before.height())
        w, h = self.before.width() * k, self.before.height() * k
        return QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)

    # что показываем
    def show_pair(self, before, after=None, reveal=False, subject=None, shape=None):
        thinking = self.mode == "think"
        self.halt()
        if before is None or self.before is None or before.cacheKey() != self.before.cacheKey():
            self.zoom, self.pan = 1.0, QPointF()
        self.before, self.after, self.subject = before, after, subject
        self.cut = 1.0 if after is None else .42
        self.glow = None
        if after is not None and reveal and shape is not None:
            self.cut = 0.0
            self.make_glow(shape)
            self.since = time.monotonic() - (.32 * SPAN if thinking else 0.0)
            self.mode = "flip"
            self.frames.start(self.STEP)
        self.setCursor(Qt.SizeHorCursor if after is not None else Qt.ArrowCursor)
        self.update()

    def make_glow(self, shape):
        """shape: альфа предмета (Pillow «L») размером с показанное фото."""
        from PIL import Image
        area = self.fitted()
        size = (max(int(area.width()), 8), max(int(area.height()), 8))
        small = shape.resize(size, Image.BILINEAR)
        box = small.point(lambda v: 255 if v > 127 else 0).getbbox()
        if not box:
            return
        centre = QPointF((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        self.glow = (glow_masks(small, 5), centre, QRectF(*box[:2], box[2] - box[0], box[3] - box[1]))

    def frame_masks(self, area):
        size = (int(area.width()), int(area.height()))
        if self.edge_glow is None or self.edge_glow[0] != size:
            from PIL import Image, ImageDraw
            shape = Image.new("L", size, 0)
            ImageDraw.Draw(shape).rounded_rectangle((3, 3, size[0] - 4, size[1] - 4), 15, fill=255)
            self.edge_glow = (size, glow_masks(shape, 9))
        return self.edge_glow[1]

    def think(self, on):
        if on and self.after is None and self.before is not None:
            if self.mode != "think":
                self.run("think")
        elif self.mode == "think":
            self.halt()
            self.update()

    def tick(self):
        if self.mode == "flip" and time.monotonic() - self.since >= SPAN:
            self.halt()
            self.anim = animate(self, 0.0, .42, 600, self._settle, QEasingCurve.InOutCubic)
            self.anim.destroyed.connect(self._forget)
        self.update()

    def hideEvent(self, event):
        flipping = self.mode == "flip"
        super().hideEvent(event)
        if flipping:
            self.cut = .42

    def hold(self, on):
        self.held_before = on
        self.update()

    def split_on(self):
        return (self.after is not None and self.mode == "" and self.cut > .02 and not self.held_before
                and not self.exploding)

    def finished_look(self):
        """Готовое ровно так, как оно ляжет на странице, картинкой: на нём остаётся предмет, когда фон улетел."""
        area, ratio = self.fitted(), self.devicePixelRatioF()
        image = QImage(max(2, round(area.width() * ratio)), max(2, round(area.height() * ratio)), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(ratio, ratio)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, area.width(), area.height()), 16, 16)
        p.setClipPath(shape)
        self.checker(p, QRectF(0, 0, area.width(), area.height()))
        p.drawPixmap(QRectF(0, 0, area.width(), area.height()), self.after, QRectF(self.after.rect()))
        p.end()
        return image

    def unveil(self):
        """Фон улетел: показываем готовое, черта плавно встаёт на место."""
        self.veiled = False
        if self.after is not None and self.mode == "":
            self.anim = animate(self, 0.0, .42, 600, self._settle, QEasingCurve.InOutCubic)
            self.anim.destroyed.connect(self._forget)
        self.update()

    # разбор на слои
    def toggle_layers(self):
        goal = 0.0 if self.exploding and self.explode > .5 else 1.0
        if self.ex_anim:
            self.ex_anim.stop()
        self.exploding = True

        def step(v):
            self.explode = v
            self.update()

        def end():
            self.ex_anim = None
            if goal == 0.0:
                self.exploding = False
                self.update()

        self.ex_anim = animate(self, self.explode, goal, 900, step, SWING, end)
        return goal == 1.0

    def collapse(self):
        if self.ex_anim:
            self.ex_anim.stop()
            self.ex_anim = None
        self.explode, self.exploding = 0.0, False
        self.update()

    # мышь: черту двигают только в покое
    def mousePressEvent(self, event):
        self.touched.emit()
        if self.mode or self.exploding or self.held_before:
            return
        super().mousePressEvent(event)

    # стекло
    def backdrop(self, rect):
        """Размытое то, что лежит под rect: для стеклянных деталей поверх фото."""
        if self.frame is None:
            return None
        key = (self.frame.cacheKey(), rect.x(), rect.y(), rect.width(), rect.height())
        if key not in self.blur_cache:
            if len(self.blur_cache) > 24:
                self.blur_cache.clear()
            ratio = self.frame.devicePixelRatio()
            grow = 18
            part = self.frame.copy(int((rect.x() - grow) * ratio), int((rect.y() - grow) * ratio),
                                   int((rect.width() + 2 * grow) * ratio),
                                   int((rect.height() + 2 * grow) * ratio))
            tiny = part.scaled(max(part.width() // 12, 1), max(part.height() // 12, 1),
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            soft = tiny.scaled(part.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            g = int(grow * ratio)
            self.blur_cache[key] = soft.copy(g, g, soft.width() - 2 * g, soft.height() - 2 * g)
        return self.blur_cache[key]

    # рисунок
    def checker(self, p, area):
        p.fillRect(area, QColor(T["card"]))
        step, colour = 9, QColor("#2b2724" if dark() else "#ECE6DC")
        for row in range(int(area.height() // step) + 1):
            for column in range(row % 2, int(area.width() // step) + 1, 2):
                p.fillRect(QRectF(area.left() + column * step, area.top() + row * step, step, step), colour)

    def paintEvent(self, _):
        if self.veiled and self.bare:                  # под сканером рисовать нечего, а он просит кадр за кадром
            return
        ratio = self.devicePixelRatioF()
        frame = QImage(int(self.width() * ratio), int(self.height() * ratio),
                       QImage.Format_ARGB32_Premultiplied)
        frame.setDevicePixelRatio(ratio)
        frame.fill(Qt.transparent)
        p = QPainter(frame)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.paint_scene(p)
        p.end()
        self.frame = frame
        q = QPainter(self)
        q.drawImage(0, 0, frame)
        q.end()

    def paint_scene(self, p):
        plate = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if not self.bare:
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(plate, 26, 26)
        if self.before is None or self.before.isNull() or self.veiled:
            return
        flat = 1 - min(self.explode * 3.6, 1.0) if self.exploding else 1.0  # плоский вид гаснет быстрее
        if flat > 0:
            p.save()
            p.setOpacity(flat)
            self.paint_flat(p)
            p.restore()
        if self.exploding:
            p.save()
            p.setOpacity(1 - flat)
            self.paint_layers(p)
            p.restore()

    def paint_flat(self, p):
        area = self.place()
        shape = QPainterPath()
        shape.addRoundedRect(area.intersected(self.inner()) if self.zoom > 1 else area, 16, 16)
        p.save()
        p.setClipPath(shape)
        if self.after is None or self.held_before:
            p.drawPixmap(area, self.before, QRectF(self.before.rect()))
            if self.mode == "think":
                self.paint_edge_glow(p, area, 1.0)
            p.restore()
            return
        self.checker(p, area)
        p.drawPixmap(area, self.after, QRectF(self.after.rect()))
        if self.mode == "flip":
            self.paint_reveal(p, area)
            p.restore()
            return
        x = area.left() + area.width() * self.cut
        if self.cut > 0:
            p.save()
            p.setClipRect(QRectF(area.left(), area.top(), x - area.left(), area.height()), Qt.IntersectClip)
            p.drawPixmap(area, self.before, QRectF(self.before.rect()))
            p.restore()
            p.fillRect(QRectF(x - 1, area.top(), 2, area.height()), QColor(255, 255, 255, 230))
        p.restore()
        if self.split_on():
            self.paint_tags(p, area)
            self.paint_handle(p, x)

    def paint_tags(self, p, area):
        p.setFont(face(11, 600))
        metrics = QFontMetricsF(p.font())
        for text, left in (("До", True), ("После", False)):
            wide = metrics.horizontalAdvance(text) + 20
            x = area.left() + 12 if left else area.right() - 12 - wide
            pill = QRectF(x, area.top() + 12, wide, 25)
            glass_shadow(p, pill, 12.5)
            glass(p, pill, 12.5, self.blur_of(p, pill))
            p.setPen(QColor(T["fg"]))
            p.drawText(pill, Qt.AlignCenter, text)

    def blur_of(self, p, rect):
        """Размытое под пилюлей, пока кадр ещё рисуется: берём прошлый кадр."""
        return self.backdrop(rect) if self.frame is not None else None

    def paint_handle(self, p, x):
        lens = QRectF(x - 17, self.height() / 2 - 32, 34, 64)
        glass_lens(p, lens, 17)
        icon(p, "handle", QRectF(lens.center().x() - 9, lens.center().y() - 9, 18, 18), T["fg"], 2)

    def paint_edge_glow(self, p, area, alpha):
        if alpha <= 0:
            return
        if self.mode == "think":
            alpha *= smooth(0, .14 * SPAN, time.monotonic() - self.since)
        turn = -math.degrees(time.monotonic() * 1.4)
        masks = self.frame_masks(area)
        centre = QPointF(area.width() / 2, area.height() / 2)
        for mask, weight in masks:
            p.setOpacity(alpha * weight)
            p.drawImage(QRectF(area.topLeft(), QSize(mask.width(), mask.height())), tinted(mask, turn, centre))
        p.setOpacity(1)

    def paint_reveal(self, p, area):
        """Сияние после того, как маска готова: t идёт от 0 до 1 за SPAN секунд."""
        t = min((time.monotonic() - self.since) / SPAN, 1.0)
        fade = smooth(.32, .72, t)
        if fade < 1:
            p.setOpacity(1 - fade)
            p.drawPixmap(area, self.before, QRectF(self.before.rect()))
            p.setOpacity(1)
        self.paint_edge_glow(p, area, smooth(0, .14, t) * (1 - smooth(.42, .66, t)))
        if self.glow is None:
            return
        masks, centre, box = self.glow
        alpha = smooth(.4, .58, t) * (1 - smooth(.8, 1, t))
        if alpha > 0:
            k = 1.1 + (1.0 - 1.1) * smooth(.4, .66, t)
            turn = -math.degrees(time.monotonic() * 2.2)
            p.save()
            p.translate(area.topLeft() + centre)
            p.scale(k, k)
            p.translate(-centre)
            for mask, weight in masks:
                p.setOpacity(alpha * weight)
                p.drawImage(QPointF(0, 0), tinted(mask, turn, centre))
            p.restore()
            p.setOpacity(1)
        self.paint_shine(p, area, (t - .74) / .22, box)

    def paint_shine(self, p, area, t, box):
        if t <= 0 or t >= 1 or self.subject is None:
            return
        layer = QImage(int(area.width()), int(area.height()), QImage.Format_ARGB32_Premultiplied)
        layer.fill(Qt.transparent)
        q = QPainter(layer)
        q.setRenderHint(QPainter.Antialiasing)
        half = max(box.width() * .37, 40)
        x = box.left() - half * .6 + (box.width() + half * 1.6) * t
        band = QLinearGradient(x - half, 0, x + half, 0)
        band.setColorAt(0, QColor(255, 255, 255, 0))
        band.setColorAt(.5, QColor(255, 255, 255, 140))
        band.setColorAt(1, QColor(255, 255, 255, 0))
        middle = area.height() / 2
        q.translate(x, middle)
        q.shear(-math.tan(math.radians(18)), 0)
        q.translate(-x, -middle)
        q.fillRect(QRectF(x - half, 0, half * 2, area.height()), band)
        q.resetTransform()
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.drawPixmap(QRectF(0, 0, area.width(), area.height()), self.subject, QRectF(self.subject.rect()))
        q.end()
        p.drawImage(area.topLeft(), layer)

    # слои в объёме: rotateX(55°) rotateZ(−32°) scale(.74), перспектива 1500
    def project(self, area, z, e):
        ax, az, s = math.radians(55 * e), math.radians(-32 * e), 1 - .26 * e
        centre = QPointF(self.width() / 2, self.height() / 2)
        corners = []
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            px, py, pz = x * area.width() / 2 * s, y * area.height() / 2 * s, z * e * s
            px, py = px * math.cos(az) - py * math.sin(az), px * math.sin(az) + py * math.cos(az)
            py, pz = py * math.cos(ax) - pz * math.sin(ax), py * math.sin(ax) + pz * math.cos(ax)
            k = 1500 / (1500 - pz)
            corners.append(QPointF(centre.x() + px * k, centre.y() + py * k))
        return QPolygonF(corners)

    def paint_layers(self, p):
        area = self.fitted()
        e = self.explode
        source = QRectF(0, 0, area.width(), area.height())
        flat_poly = QPolygonF([source.topLeft(), source.topRight(), source.bottomRight(), source.bottomLeft()])
        for z, title, draw in ((-90, "Новый фон", self.paint_back_layer),
                               (110, "Объект", self.paint_subject_layer)):
            poly = self.project(area, z, e)
            matrix = QTransform()
            if not QTransform.quadToQuad(flat_poly, poly, matrix):
                continue
            if z < 0 and e > 0:
                p.save()
                p.setPen(Qt.NoPen)
                for grow, alpha in ((14, 10), (8, 16), (3, 24)):
                    p.setBrush(QColor(29, 20, 10, int(alpha * e)))
                    p.drawPolygon(QPolygonF([c + QPointF(0, 22 + grow * .3) for c in self.grown(poly, grow - 8)]))
                p.restore()
            p.save()
            p.setTransform(matrix, True)
            clip = QPainterPath()
            clip.addRoundedRect(source, 14, 14)
            p.setClipPath(clip)
            draw(p, source)
            p.setClipping(False)
            if e > 0:
                p.setOpacity(min(e * 1.6, 1.0))
                p.setFont(face(12, 600))
                wide = QFontMetricsF(p.font()).horizontalAdvance(title) + 22
                pill = QRectF(12, 12, wide, 26)
                glass(p, pill, 13)
                p.setPen(QColor(T["fg"]))
                p.drawText(pill, Qt.AlignCenter, title)
            p.restore()

    @staticmethod
    def grown(poly, by):
        c = QPointF(sum(pt.x() for pt in poly) / 4, sum(pt.y() for pt in poly) / 4)
        out = []
        for pt in poly:
            d = pt - c
            length = max(math.hypot(d.x(), d.y()), 1)
            out.append(pt + d * (by / length))
        return out

    def paint_back_layer(self, p, rect):
        back = self.back_fill
        if isinstance(back, QPixmap) and not back.isNull():
            k = max(rect.width() / back.width(), rect.height() / back.height())
            w, h = back.width() * k, back.height() * k
            p.drawPixmap(QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h), back,
                         QRectF(back.rect()))
        elif isinstance(back, QColor):
            p.fillRect(rect, back)
        else:
            self.checker(p, rect)

    def paint_subject_layer(self, p, rect):
        if self.cut_out is not None:
            p.drawPixmap(rect, self.cut_out, QRectF(self.cut_out.rect()))


class Drop(Empty):
    glyph = "cut:person"


# --- главная карточка: пока фон не убран ---
class Hero(QWidget):
    """Стоит вверху колонки вместо серых ползунков: рисунок, что получится, и место для главной кнопки (её кладёт инструмент)."""
    HIGH = 316
    FOOT = 68                                     # снизу под кнопку и выбор папки
    FACTS = (("shield", "На компьютере"), ("brush", "Кисть после"), ("layers", "Новый фон"))

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.75, .75, -.75, -.75)
        shape = QPainterPath()
        shape.addRoundedRect(box, 26, 26)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)                       # мягкий отсвет «Сияния» за рисунком
        for x, tone, wide in ((.24, IRI[0], 112), (.52, IRI[1], 96), (.80, IRI[3], 112)):
            spot = QPointF(box.width() * x, 30)
            glow = QRadialGradient(spot, wide)
            ink = QColor(tone)
            ink.setAlpha(46 if dark() else 40)
            glow.setColorAt(0, ink)
            ink = QColor(ink)
            ink.setAlpha(0)
            glow.setColorAt(1, ink)
            p.fillRect(QRectF(spot.x() - wide, spot.y() - wide, 2 * wide, 2 * wide), glow)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1.2))
        p.drawPath(shape)
        middle = box.center().x()
        for turn, shift in ((-11, -26), (10, 26)):          # две «шахматки» веером: то, что останется вокруг объекта
            p.save()
            p.translate(middle + shift, 62)
            p.rotate(turn)
            tile = QPainterPath()
            tile.addRoundedRect(QRectF(-27, -32, 54, 64), 12, 12)
            p.fillPath(tile, QColor(T["soft"]))
            p.setClipPath(tile)
            step = 9
            for row in range(8):
                for column in range(row % 2, 6, 2):
                    p.fillRect(QRectF(-27 + column * step, -32 + row * step, step, step), QColor(T["line"]))
            p.restore()
        p.drawImage(QRectF(middle - 46, 18, 92, 92), voiceparts.badge("cut:person"))
        p.setPen(QColor(T["fg"]))
        p.setFont(face(18, 700))
        p.drawText(QRectF(0, 116, box.width(), 26), Qt.AlignCenter, "Только главное")
        p.setPen(QColor(T["mu"]))
        p.setFont(face(12, 500))
        p.drawText(QRectF(0, 142, box.width(), 20), Qt.AlignCenter, "Человек, товар или кот")
        row = QRectF(box.left() + 14, 176, box.width() - 28, 62)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(row, 18, 18)
        cell = row.width() / len(self.FACTS)
        p.setFont(face(10, 600))
        for n, (glyph, words) in enumerate(self.FACTS):
            x = row.left() + n * cell
            icon(p, glyph, QRectF(x + cell / 2 - 10, row.top() + 11, 20, 20), T["ac"])
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(x, row.top() + 37, cell, 16), Qt.AlignCenter, words)


# --- панель «Слои» ---
class Layer(QWidget):
    """Карточка слоя: миниатюра, название и строка под ним; раскрытая — с настройками."""
    opened = Signal()
    HEAD = 60  # рамка и шапка
    RING = 2   # место под кольцо раскрытой карточки

    def __init__(self, title, parent):
        super().__init__(parent)
        self.title, self.note, self.thumb = title, "", None
        self.open, self.turn, self.anim = False, 0.0, None
        self.body, self.can_open = 0, True
        self.setCursor(Qt.ArrowCursor)

    def box(self):
        r = self.RING
        return QRectF(r, r, self.width() - 2 * r, self.height() - 2 * r)

    def set_open(self, on, animated=True):
        if on == self.open:
            return
        self.open = on
        halt_anim(self.anim)
        if animated and self.isVisible():
            self.anim = animate(self, self.turn, 1.0 if on else 0.0, 400, self._turn, SWING)
        else:
            self.turn = 1.0 if on else 0.0
        self.update()

    def _turn(self, v):
        self.turn = v
        getattr(self.parentWidget(), "place_layers", lambda: None)()
        self.update()

    def outer(self):
        """Высота вместе с местом под кольцо."""
        return int(round(self.HEAD + 1 + self.body * self.turn)) + 2 * self.RING

    def mousePressEvent(self, event):
        if event.position().y() <= self.RING + self.HEAD and self.isEnabled() and self.can_open:
            self.opened.emit()

    def paintEvent(self, _):
        p = painter(self)
        box = self.box()
        p.setPen(pick(1.2, self.turn) if self.turn > .02 else Qt.NoPen)
        p.setBrush(cool())   # подложка на плашке справа: холодный серый, внутри светлее
        p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), 23.5, 23.5)
        thumb = QRectF(box.left() + 11, box.top() + 11, 52, 39)
        shape = QPainterPath()
        shape.addRoundedRect(thumb, 10, 10)
        p.save()
        p.setClipPath(shape)
        p.fillRect(thumb, QColor(T["soft"]))
        if self.thumb is not None:
            self.thumb(p, thumb)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(thumb.adjusted(-.5, -.5, .5, .5), 10.5, 10.5)
        left = thumb.right() + 12
        p.setFont(face(14, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left, box.top() + 13, box.width() - left - 36, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(face(11, 400))
        p.setPen(QColor(T["mu"]))
        wide = box.width() - left - 36
        p.drawText(QRectF(left, box.top() + 31, wide, 17), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.note, Qt.ElideRight, wide))
        p.save()
        chevron = QPointF(box.right() - 14 - 9, box.top() + self.HEAD / 2 + .5)
        p.translate(chevron)
        p.rotate(180 * self.turn)
        icon(p, "chev", QRectF(-9, -9, 18, 18), T["mu"])
        p.restore()


def halt_anim(anim):
    if anim is not None:
        try:
            anim.stop()
        except RuntimeError:
            pass


class Slide(Glide):
    """Ползунок внутри карточки слоя: на светлой заливке, высота 56, целые значения."""

    def __init__(self, glyph, name, low, high, value, default=None):
        sign = (lambda v: f"{v:+.0f}" if v else "0") if low < 0 else (lambda v: f"{v:.0f}")
        super().__init__("cut:" + glyph, name, low, high, value, value if default is None else default, sign)
        self.setFixedHeight(56)

    def set(self, value):
        super().set(round(value))

    KNOB = 26

    def track(self):
        """Дорожка под подписью, во всё место справа от значка: маленькой линзе есть где ходить."""
        long = min(LONG, max(self.width() - 62 - 14, 60))
        return QRectF(62, 28, long, 22)

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        p.drawImage(QRectF(9, 6.5, 43, 43), badge(self.glyph))
        area = self.track()
        line = QRectF(area.x(), 7, area.width(), 20)
        p.setFont(face(13, 600))
        p.setPen(QColor(T["ac" if self.hasFocus() else "fg"]))
        p.drawText(line, Qt.AlignRight | Qt.AlignVCenter, self.show_value(self.value).replace("-", "−"))
        p.setPen(QColor(T["mu"]))
        p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, self.name)
        way, half = area.width() - self.KNOB, self.KNOB / 2
        spot = lambda value: area.x() + half + (value - self.low) / max(self.high - self.low, 1e-6) * way
        middle, x, zero = area.center().y(), spot(self.value), spot(max(self.low, min(0, self.high)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(area.x(), middle - 2, area.width(), 4), 2, 2)
        if self.low < 0:                               # от нуля: влево минус, вправо плюс
            p.drawRoundedRect(QRectF(zero - 1, middle - 5, 2, 10), 1, 1)
        start = zero if self.low < 0 else area.x()
        p.setBrush(QColor(T["ac"]))
        if abs(x - start) > 1:
            p.drawRoundedRect(QRectF(min(start, x), middle - 2, abs(x - start), 4), 2, 2)
        glass_lens(p, QRectF(x - half, middle - 9, self.KNOB, 18), 9)


class Switch(QAbstractButton):
    """Тумблер 48×28 с линзой."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(48, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.spot, self.anim = 0.0, None
        self.toggled.connect(self._slide)

    def _slide(self, on):
        halt_anim(self.anim)
        goal = 1.0 if on else 0.0
        if self.isVisible():
            self.anim = animate(self, self.spot, goal, 380, self._move, OVERSHOOT)
        else:
            self.spot = goal

    def _move(self, v):
        self.spot = v
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(fill(), T["ac"], min(max(self.spot, 0), 1)))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
        glass_lens(p, QRectF(3 + 20 * self.spot, 3, 22, 22), 11)


class Option(QWidget):
    """Строка «Без каймы»: стеклянный значок, название, пояснение и тумблер."""

    def __init__(self, glyph, title, note, parent):
        super().__init__(parent)
        self.glyph, self.title, self.note = "cut:" + glyph, title, note
        self.switch = Switch(self)
        self.setFixedHeight(44)

    def resizeEvent(self, _):
        self.switch.move(self.width() - 6 - 48, 8)

    def mousePressEvent(self, _):
        if self.isEnabled():
            self.switch.toggle()

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.drawImage(QRectF(4, .5, 43, 43), badge(self.glyph))
        p.setFont(face(14, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(57, 4.5, self.width() - 120, 18), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(face(11, 400))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(57, 22.5, self.width() - 120, 16), Qt.AlignLeft | Qt.AlignVCenter, self.note)


class Soft(QAbstractButton):
    """Кнопка на светлой заливке со значком: «Подправить кистью», «Отменить», «Сбросить»."""

    def __init__(self, glyph, text, parent, size=17):
        super().__init__(parent)
        self.glyph, self.size_ = glyph, size
        self.setText(text)
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.underMouse() and self.isEnabled() else fill())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 19.5, 19.5)
        p.setFont(face(13, 500))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = (self.width() - wide - self.size_ - 8) / 2
        icon(p, self.glyph, QRectF(x, (self.height() - self.size_) / 2, self.size_, self.size_), T["fg"])
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(x + self.size_ + 8, 0, wide + 4, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())


class Choice(Segments):
    """Переключатель «Стекло» со значком и словом в каждой ячейке."""

    def __init__(self, options, current, cell, wide=298):
        super().__init__([(key, "") for key, _, _ in options], current, cell, 34, True)
        self.glyphs = [glyph for _, glyph, _ in options]
        self.words = [text for _, _, text in options]
        for item, text in zip(self.buttons, self.words):
            item.setToolTip(text)
            item.setAccessibleName(text)
        self.edge_ = (wide - cell * len(options)) / 2
        self.setFixedWidth(wide)
        self.layout().setContentsMargins(int(self.edge_), 0, int(self.edge_), 0)

    def paintEvent(self, event):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(self.rect()), 17, 17)
        p.translate(self.edge_, 0)
        glass_lens(p, QRectF(self.pos_ * self.cell + 4, 4, self.cell - 8, 26), 13)
        p.setFont(face(13, 500))
        metrics = QFontMetricsF(p.font())
        for i, (glyph, text) in enumerate(zip(self.glyphs, self.words)):
            ink = T["fg" if i == self.index else "mu"]
            wide = metrics.horizontalAdvance(text) + 17 + 6
            x = i * self.cell + (self.cell - wide) / 2
            icon(p, glyph, QRectF(x, 8.5, 17, 17), ink)
            p.setPen(QColor(ink))
            p.drawText(QRectF(x + 23, 0, wide, 34), Qt.AlignLeft | Qt.AlignVCenter, text)


class Backs(Swatches):
    """Кружки фона в капсуле со стеклянной линзой на выбранном."""
    STEP = 34

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(self.STEP * len(self.KEYS) + 8, 42)
        self.spot, self.anim, self.tinted = float(self.index), None, False
        self.picture_pix = None

    def choose(self, index):
        if index != self.index:
            halt_anim(self.anim)
            if self.isVisible():
                self.anim = animate(self, self.spot, float(index), 380, self._move, OVERSHOOT)
            else:
                self.spot = float(index)
        super().choose(index)

    def _move(self, v):
        self.spot = max(0.0, min(len(self.KEYS) - 1.0, v))
        self.update()

    def mousePressEvent(self, event):
        index = int((event.position().x() - 4) // self.STEP)
        if 0 <= index < len(self.KEYS):
            self.press(index)

    def mouseMoveEvent(self, event):
        index = int((event.position().x() - 4) // self.STEP)
        if 0 <= index < len(self.NAMES):
            self.setToolTip(self.NAMES[index])

    def paint_dot(self, p, key, c):
        shape = QPainterPath()
        shape.addEllipse(c, 11, 11)
        p.save()
        p.setClipPath(shape)
        box = QRectF(c.x() - 11, c.y() - 11, 22, 22)
        if key == "clear":
            p.fillRect(box, QColor(T["card"]))
            for row in range(3):
                for column in range(row % 2, 3, 2):
                    p.fillRect(QRectF(box.left() + column * 9 - 2.5, box.top() + row * 9 - 2.5, 9, 9),
                               QColor("#2b2724" if dark() else "#ECE6DC"))
        elif key == "color":
            if self.tinted:
                p.fillRect(box, QColor(self.custom))
            else:
                wheel = QConicalGradient(c, 90)
                for k, colour in enumerate(("#ff5c5c", "#a46bff", "#4db8ff", "#5ad17a", "#ffd84d", "#ff5c5c")):
                    wheel.setColorAt(k / 5, QColor(colour))
                p.fillRect(box, wheel)
        elif key == "image":
            if self.picture_pix is not None and not self.picture_pix.isNull():
                pix = self.picture_pix
                k = max(22 / pix.width(), 22 / pix.height())
                w, h = pix.width() * k, pix.height() * k
                p.drawPixmap(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), pix, QRectF(pix.rect()))
            else:
                ramp = QLinearGradient(box.topLeft() + QPointF(4, 0), box.bottomRight() - QPointF(4, 0))
                ramp.setColorAt(0, QColor("#ffcf8a"))
                ramp.setColorAt(.55, QColor("#ff7a59"))
                ramp.setColorAt(1, QColor("#5b2f8f"))
                p.fillRect(box, ramp)
        else:
            p.fillRect(box, QColor(T["ac"] if key == "accent" else key))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(29, 20, 10, 31), 1))
        p.drawEllipse(c, 10.5, 10.5)

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(self.rect()), 21, 21)
        glass_lens(p, QRectF(4 + self.spot * self.STEP, 4, 34, 34), 17)
        for i, key in enumerate(self.KEYS):
            self.paint_dot(p, key, QPointF(4 + self.STEP * (i + .5), 21))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawEllipse(QPointF(4 + self.STEP * (self.index + .5), 21), 16, 16)


class Where(QAbstractButton):
    """Капсула «Куда сохранить»: папка, слово и галочка вниз."""
    WORDS = {"near": "Рядом с фото", "lovi": "В папку LOVI", "pick": "Своя папка"}

    def __init__(self, parent):
        super().__init__(parent)
        self.key = "near"
        self.setFixedHeight(52)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)

    def show_key(self, key):
        self.key = key
        self.setAccessibleName("Куда сохранить: " + self.WORDS[key])
        self.setToolTip("Куда сохранить: " + self.WORDS[key])
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.underMouse() and self.isEnabled() else cool())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.height() / 2 - .5,
                          self.height() / 2 - .5)
        icon(p, "folder", QRectF(self.width() / 2 - 19, self.height() / 2 - 9, 18, 18), T["fg"])
        icon(p, "chev", QRectF(self.width() / 2 + 3, self.height() / 2 - 8, 16, 16), T["mu"])


class Go(ActButton):
    """Главная кнопка: 52 в высоту, значок и слово; во время работы заполняется светом."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        self.glyph = "wand"

    def paintEvent(self, event):
        p = painter(self)
        rect = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(rect, 26, 26)
        on = self.isEnabled()
        tone = {"done": T["ok"], "error": T["soft"]}.get(self.mode, T["ac"])
        if not on:
            tone = T["soft"]
        elif self.mode == "ready" and self.underMouse():
            tone = T["ac2"]
        p.fillPath(shape, QColor(tone))
        ink = {"error": T["bad"]}.get(self.mode, "#FFFFFF" if self.mode == "done" else T["on"])
        if not on:
            ink = T["mu"]
        if self.mode == "run":
            p.save()
            p.setClipPath(shape)
            p.fillRect(QRectF(0, 0, rect.width() * self.shown, rect.height()), QColor(255, 255, 255, 64))
            p.restore()
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["fg"]), 1.2))
            p.drawPath(shape)
        text = self.text_now()
        glyph = None if self.mode in ("run", "error") else self.glyph
        p.setFont(face(15, 600))
        metrics = QFontMetricsF(p.font())
        text = metrics.elidedText(text, Qt.ElideRight, int(rect.width() - 60))
        wide = metrics.horizontalAdvance(text) + (27 if glyph else 0)
        x = (rect.width() - wide) / 2
        if glyph:
            icon(p, glyph, QRectF(x, (rect.height() - 18) / 2, 18, 18), ink)
            x += 27
        p.setPen(QColor(ink))
        p.drawText(QRectF(x, 0, wide + 4, rect.height()), Qt.AlignLeft | Qt.AlignVCenter, text)

    def text_now(self):
        if self.mode != "run":
            return self.text()
        if self.underMouse():
            return "Нажми, чтобы отменить"
        return self.caption or "Убираю…"


class Note(QWidget):
    """Подсказка под кистью: 12 пт, приглушённая, переносится по словам."""

    def __init__(self, parent):
        super().__init__(parent)
        self.text = ""
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def need(self, width):
        metrics = QFontMetricsF(face(12, 400))
        return int(metrics.boundingRect(QRectF(0, 0, width, 400), Qt.TextWordWrap, self.text).height() + 2)

    def set_text(self, text):
        if text != self.text:
            self.text = text
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(face(12, 400))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(self.rect()), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.text)
