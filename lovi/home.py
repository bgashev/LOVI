"""Главный экран: пять папок с предметами, инструменты строками и поле «что сделать»."""
import math
import re
import time

from PySide6.QtCore import QByteArray, QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLineEdit, QWidget

from .accent import shades
from .hotkey import art
from .parts import font
from .widgets import T
from . import tips

CORAL, PEACH = "#ff5c39", "#ffb49c"


def _box(x, y, w, h, r, fill):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>'


def _dot(x, y, r, fill):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def _shape(d, fill):
    return f'<path d="{d}" fill="{fill}"/>'


def _line(d, colour=None, width=3):
    colour = colour or shades()[0]
    return (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def things(dark, paper, hole):
    """Предмет каждого инструмента на поле 48×48 в цветах темы."""
    D = dark
    K, Q = shades()[:2]
    sheet = f'fill="{paper}" stroke="#9b9388" stroke-width="1.5"'

    def page(x, y):
        return f'<path d="M{x} {y}h14l8 8v26h-22z" {sheet}/>'

    def card(x, y, w, h, r):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" {sheet}/>'

    return {
        "loader": _box(8, 32, 32, 9, 4.5, D) + _shape("M19 6h10v12h8L24 30 11 18h8z", K),
        "editor": _box(6, 8, 36, 18, 5, D) + _shape("M20 12l10 5-10 5z", K) + _box(6, 30, 20, 8, 3, Q)
        + _box(28, 30, 14, 8, 3, D) + _line("M25 27v15"),
        "video": _dot(13, 34, 6, K) + _dot(35, 34, 6, K) + _line("M17 29L34 7M31 29L14 7", D, 4),
        "record": _box(5, 9, 38, 27, 6, D) + _dot(24, 22.5, 7, K) + _box(17, 39, 14, 3, 1.5, Q),
        "webcam": _box(6, 13, 26, 23, 7, D) + _shape("M33 20l10-6v21l-10-6z", Q) + _dot(19, 24.5, 6, K),
        "viewplayer": _dot(24, 24, 19, D) + _shape("M19 15l15 9-15 9z", K),
        "convert": _box(5, 6, 22, 22, 6, D) + _dot(32, 32, 12, K)
        + _line("M33 10q8 1 8 10M15 38q-8-1-8-8", Q),
        "compress": _box(10, 18, 28, 12, 4, K) + _shape("M17 5h14l-7 10z", D)
        + _shape("M17 43h14l-7-10z", D),
        "audio": _line("M8 20v8M14 14v20M34 12v24M40 19v10", D, 4) + _line("M20 17v14M26 21v6", Q, 4)
        + _box(18, 8, 2.5, 32, 1, K) + _box(28, 8, 2.5, 32, 1, K),
        "voice": _box(18, 6, 13, 23, 6.5, D) + _line("M12 23q0 13 12.5 13T37 23M24.5 36v6", D)
        + _line("M9 9l30 31", K, 4),
        "analysis": _box(6, 27, 7, 15, 3, Q) + _box(17, 16, 7, 26, 3, D) + _box(28, 22, 7, 20, 3, Q)
        + _dot(35, 13, 7, K) + _line("M41 13V3"),
        "metro": _shape("M17 6h14l8 36H9z", D) + _line("M24 34L34 10") + _dot(31, 17, 4, K),
        "tuner": _line("M16 6v15q0 9 8 9t8-9V6", D, 5) + _line("M24 30v12", D, 5) + _dot(24, 14, 4, K),
        "notes": _line("M19 36V11l19-5v25", D, 4) + _dot(13, 36, 7, K) + _dot(32, 31, 7, K),
        "dictate": _box(5, 8, 38, 25, 10, D) + _shape("M14 31l-3 11 12-10z", D)
        + _line("M15 18v5M21 14v13M27 17v7M33 19v3"),
        "photo": card(6, 7, 36, 34, 6) + _box(10, 11, 28, 19, 3, Q)
        + _shape("M10 30l9-11 7 7 4-3 8 7z", K) + _line("M12 36h24", D) + _dot(28, 36, 4, K),
        "cutout": "".join(_box(x, y, 12, 12, 2, Q) for x, y in
                          ((6, 6), (30, 6), (18, 18), (6, 30), (30, 30)))
        + _dot(24, 19, 9, D) + _shape("M9 42q2-14 15-14t15 14z", K),
        "upscale": _box(6, 26, 16, 16, 4, Q) + _box(17, 6, 25, 25, 6, D) + _line("M26 22l8-8M27 14h7v7"),
        "vector": _line("M9 37C13 8 35 8 39 37", D) + _box(5, 33, 9, 9, 2, K) + _box(34, 33, 9, 9, 2, K)
        + _line("M11 15.5h26", Q, 2) + _dot(24, 15.5, 5, Q),
        "viewphoto": '<g transform="rotate(-8 24 24)">' + card(9, 6, 30, 36, 4) + _box(13, 10, 22, 22, 2, Q)
        + _shape("M13 32l8-10 6 7 3-3 5 6z", K) + "</g>",
        "viewcdr": _box(7, 7, 26, 26, 5, D) + _dot(30, 30, 13, Q) + _shape("M22 22l16 6-7 3-3 7z", K),
        "viewpdf": _box(10, 6, 28, 36, 7, D) + _shape("M27 6h4a7 7 0 0 1 7 7v3h-7a4 4 0 0 1-4-4z", K)
        + _line("M17 25h14M17 31h14M17 37h8", Q, 3),
        "split": '<g transform="rotate(-10 14 26)">' + page(4, 9) + '</g><g transform="rotate(10 34 26)">'
        + page(23, 9) + "</g>" + _line("M24 5v38", K, 2.5),
        "join": page(7, 5) + page(19, 11) + _dot(35, 35, 9, K) + _line("M31 35h8M35 31v8", "#ffffff"),
        "order": card(6, 10, 16, 22, 3) + _box(26, 16, 16, 22, 3, D) + _line("M13 39q8 7 19 3M32 42l-1-7")
        + _line("M35 9q-8-7-19-3M16 6l1 7"),
        "bridge": _box(4, 12, 15, 26, 4, D) + _box(29, 12, 15, 26, 4, D) + _dot(24, 25, 5, K)
        + _line("M13 8q11-8 22 0", Q),
        "qr": _box(6, 6, 15, 15, 4, D) + _box(27, 6, 15, 15, 4, D) + _box(6, 27, 15, 15, 4, D)
        + _box(11, 11, 5, 5, 1, Q) + _box(32, 11, 5, 5, 1, Q) + _box(11, 32, 5, 5, 1, Q)
        + _box(27, 27, 7, 7, 2, K) + _box(35, 35, 7, 7, 2, K),
        "viewarchive": _box(7, 14, 34, 28, 5, D) + _box(5, 8, 38, 10, 4, Q) + _box(20, 22, 8, 12, 3, K),
        "viewtorrent": _line("M12 8v17a12 12 0 0 0 24 0V8", D, 9) + _box(7.5, 6, 9, 8, 1, K)
        + _box(31.5, 6, 9, 8, 1, K),
        "touchpad": _box(10, 4, 28, 40, 8, D) + _dot(24, 24, 9, Q) + _dot(24, 24, 4, K),
        "disk": _dot(24, 24, 18, D) + _shape("M24 24V6a18 18 0 0 1 17 24z", K) + _dot(24, 24, 6, hole),
        "llm": _dot(24, 24, 18, Q) + _dot(24, 24, 11, K) + _dot(36, 10, 4, D),
        "scanner": _box(13, 5, 22, 38, 4, D) + _box(18, 11, 12, 3, 1.5, Q) + _box(18, 30, 12, 3, 1.5, Q)
        + _box(18, 35.5, 8, 3, 1.5, Q) + _line("M5 22.500h38", K, 4.500),
        "hotkey": _box(4, 14, 24, 24, 7, D) + _box(9, 18, 14, 13, 4, Q) + _box(30, 27, 14, 14, 5, D) + _line("M28 24q12-1 9 3", Q, 2.6) + _dot(37, 13, 7.5, K)
        + _line("M37 20.500v6", Q, 2.600) + _dot(37, 34, 3.2, K),
        "qwerty": _box(3, 11, 42, 27, 7, D) + "".join(_box(8 + n * 7, 16.5, 4.5, 4.5, 1.5, Q) for n in range(5)) + _box(8, 24, 4.5, 4.5, 1.5, Q) + _box(15, 24, 18, 4.5, 2.2, Q) + _box(13, 31, 22, 3, 1.5, Q)
        + _dot(38, 13, 8, K) + _line("M34.5 11.500h7M39.500 9.500l2 2M41.500 15h-7M36.500 17l-2-2", hole, 1.7),
        "clicker": _box(4, 7, 34, 24, 7, D) + _box(10, 13, 14, 5, 2.5, Q) + _box(10, 21, 9, 4, 2, Q) + _dot(28, 24, 9, Q)
        + _shape("M25 21l17 7.500-7.200 2.600L31.500 38z", K),
        "visor": _box(4, 12, 40, 26, 13, D) + _dot(17, 25, 7.5, Q) + _dot(17, 25, 3.2, K) + _box(28, 22.500, 11, 5, 2.500, K),
        "locker": _line("M15 23v-7a9 9 0 0 1 18 0v7", Q, 5) + _box(9, 21, 30, 23, 8, D) + _dot(24, 30, 4, K) + _box(22.5, 30, 3, 8, 1.5, K),
        "widget": _box(5, 6, 38, 17, 6, D) + _box(5, 26, 17, 17, 6, K) + _box(25, 26, 18, 17, 6, D) + _box(10, 11, 16, 3.5, 1.7, Q) + _box(10, 16, 9, 2.5, 1.2, Q) + _dot(34, 34.5, 4.5, Q),
        "chat": _box(4, 7, 30, 23, 9, D) + _shape("M10 28v8l9-8z", D) + _box(18, 19, 26, 20, 8, Q) + _shape("M38 37v7l-9-7z", Q) + "".join(_dot(25 + n * 6, 29, 2.2, K) for n in range(3)),
        "dock": _box(4, 7, 40, 34, 8, D) + _box(9, 27, 30, 10, 5, Q) + _box(12, 29.5, 5, 5, 1.6, K) + _box(20.5, 25, 7, 9.5, 2.2, K) + _box(31, 29.5, 5, 5, 1.6, K),
        "timer": _box(19, 2, 10, 5, 2.5, Q) + _dot(24, 26, 17, D)
        + _shape("M24 26V9a17 17 0 0 1 14.7 25.5z", K) + _dot(24, 26, 5, hole),
    }


def folder_thing(key, dark):
    """То, что выглядывает из папки (поле 100×66)."""
    K, Q = shades()[:2]
    W = "#fffdf9"
    return {
        "video": _box(18, 6, 64, 48, 8, dark) + _shape("M43 19l18 11-18 11z", K),
        "audio": _dot(50, 34, 30, dark) + '<circle cx="50" cy="34" r="21" fill="none" stroke="#ffffff" '
        'stroke-opacity=".2"/>' + _dot(50, 34, 11, K) + _dot(50, 34, 2.5, "#ffffff"),
        "photo": '<g transform="rotate(-7 50 32)">' + _box(22, 3, 56, 58, 5, W) + _box(27, 8, 46, 38, 3, Q)
        + _dot(60, 19, 6, "#ffffff") + _shape("M27 46l15-18 12 13 7-6 12 11z", K) + "</g>",
        "pdf": _shape("M28 4h32l14 14v46H28z", W) + _shape("M60 4v14h14z", K)
        + _line("M36 28h28M36 37h28M36 46h17", "#9b9388", 3.5),
        "other": '<g transform="rotate(-10 32 29)">' + _box(17, 14, 30, 30, 8, dark) + "</g>"
        + _dot(68, 25, 15, K) + _shape("M39 56l14-24 14 24z", Q),
    }[key]


def mix(a, b, share):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * share) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def quiet(field):
    """Подсказка в поле цветом темы. Иначе Qt берёт цвет системы: на Windows в тёмном режиме
    подсказка выходит почти белой и пропадает на светлом поле."""
    palette = field.palette()
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        palette.setColor(group, QPalette.PlaceholderText, QColor(T["mu"]))
    field.setPalette(palette)


def dark_theme():
    return QColor(T["bg"]).lightness() < 128


def obj_colour():
    return "#6b6259" if dark_theme() else "#2c2825"


_cache = {}


def renderer(body, view):
    key = (body, view)
    if key not in _cache:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {view}">{body}</svg>'
        _cache[key] = QSvgRenderer(QByteArray(svg.encode()))
    return _cache[key]


def draw_thing(p, key, box):
    paper = "#e9e4db" if dark_theme() else "#ece6dc"
    known = things(obj_colour(), paper, T["card"])
    body = known.get(key) or known["photo"]         # режимы внутри «Фото» своего рисунка не имеют
    renderer(body, "48 48").render(p, box)


_folders = {}
FOLDER_ROOM = (10, 32, 146, 150)   # поля картинки вокруг папки 126×108: слева, сверху, ширина, высота


def glass_folder(key, lift):
    """Папка по эталону: предмет выглядывает, за матовым стеклом светится шар акцента.

    Тот же рисунок, что у стеклянной папки Загрузчика (loader.folder). Координаты папки 126×108,
    картинка с полями FOLDER_ROOM и втрое крупнее, чтобы стекло было чётким на любом экране.
    lift 0..1: насколько предмет выехал из папки."""
    from .mosaic import soft_copy
    step = round(max(-.2, min(lift, 1.4)) * 40)   # мелкий шаг: подъём без рывков
    tone = shades()[0]
    dark = dark_theme()
    cache = (key, step, dark, T["bg"], T["soft"], T["mu"], tone)
    if cache in _folders:
        return _folders[cache]
    left, top, wide, high = FOLDER_ROOM
    scale = 3

    def canvas():
        image = QImage(wide * scale, high * scale, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(scale, scale)
        p.translate(left, top)
        p.setPen(Qt.NoPen)
        return image, p

    whole = QRectF(-left, -top, wide, high)
    behind, p = canvas()
    p.setBrush(mix(T["soft"], T["mu"], .18))
    p.drawRoundedRect(QRectF(0, 4, 56, 30), 12, 12)
    p.drawRoundedRect(QRectF(0, 18, 126, 90), 14, 14)
    p.drawRect(QRectF(0, 16, 14, 18))  # левая грань без стыка ушка с корпусом
    p.setBrush(QColor(tone))
    p.drawEllipse(QRectF(82, 52, 32, 32))   # шар почти целиком за стеклом: светится сквозь него
    renderer(folder_thing(key, obj_colour()), "100 66").render(p, QRectF(13, 12 - 24 * step / 40, 100, 66))
    p.end()

    front = QRectF(0, 56, 126, 52)
    pane = QPainterPath()
    pane.addRoundedRect(front, 14, 14)
    image, p = canvas()
    for grow, alpha in ((6, 6), (4, 9), (2, 12)):  # мягкая тень под стеклом
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(front.adjusted(-grow, -grow + 4, grow, grow + 4), 14 + grow, 14 + grow)
    p.drawImage(whole, behind)
    p.save()
    p.setClipPath(pane)
    base = QImage(behind.size(), QImage.Format_RGB32)
    base.fill(QColor(T["bg"]))
    q = QPainter(base)
    q.drawImage(0, 0, behind)
    q.end()
    p.drawImage(whole, soft_copy(base, 16))
    tint = QColor(T["soft"])
    tint.setAlpha(150)
    p.fillRect(front, tint)
    p.restore()
    rim = QLinearGradient(0, front.top(), 0, front.bottom())
    rim.setColorAt(0, QColor(255, 255, 255, 60 if dark else 235))
    rim.setColorAt(1, QColor(255, 255, 255, 14 if dark else 80))
    p.setPen(QPen(rim, 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawPath(pane)
    p.end()
    if len(_folders) > 240:
        _folders.clear()
    _folders[cache] = image
    return image


class Lively(QAbstractButton):
    """Кнопка с плавным откликом на мышь и клавиатуру."""

    def __init__(self, key, name, parent):
        super().__init__(parent)
        self.key, self.name = key, name
        self.glow = 0.0
        self.keyed = False   # дошли клавишей Tab; фокус, который раздаёт сама система, не считается
        self.home = None
        self.veiled = False   # плитку сейчас рисует «Свет» (lightpass.py)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name)
        self.ease = QVariantAnimation(self)
        self.ease.setDuration(360)
        self.ease.setEasingCurve(QEasingCurve.OutBack)
        self.ease.valueChanged.connect(self.step)

    def step(self, value):
        self.glow = value
        self.update()

    def lean(self, to):
        self.ease.stop()
        self.ease.setStartValue(float(self.glow))
        self.ease.setEndValue(float(to))
        self.ease.start()

    def enterEvent(self, event):
        self.lean(1)

    def leaveEvent(self, event):
        self.lean(1 if self.keyed else 0)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        if self.keyed:
            self.lean(1)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.keyed = False
        self.lean(1 if self.underMouse() and self.isActiveWindow() else 0)
        super().focusOutEvent(event)

    def hideEvent(self, event):
        """Окно спрятали вместе с мышью над плиткой: подсветку не уносим с собой."""
        self.ease.stop()
        self.glow, self.keyed = 0.0, False
        super().hideEvent(event)

    def canvas(self):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        return p


class Folder(Lively):
    """Папка категории: предмет внутри выезжает под курсором."""

    def __init__(self, key, name, count, parent):
        super().__init__(key, name, parent)
        self.count = count
        self.setToolTip(f"{name}: {count}")

    def paintEvent(self, _):
        p = self.canvas()
        wide = min(self.width(), 126)
        left = (self.width() - wide) / 2
        p.translate(left, 26)   # место сверху под выезжающий предмет
        p.scale(wide / 126, wide / 126)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        room_left, room_top, room_wide, room_high = FOLDER_ROOM
        p.drawImage(QRectF(-room_left, -room_top, room_wide, room_high), glass_folder(self.key, self.glow))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QRectF(0, 118, 126, 24), Qt.AlignCenter, self.name)


class Row(Lively):
    """Инструмент строкой: предмет слева, название и пояснение справа."""

    SOON = "В разработке"
    pin_asked = Signal()              # нажали булавку
    carried = Signal(QPointF)         # карточку тянут: место мыши в окне витрины
    let_go = Signal(QPointF)
    menu_asked = Signal(object)       # правая кнопка: место на экране

    def __init__(self, key, name, note, parent, soon=False):
        super().__init__(key, name, parent)
        self.note = note
        self.soon = soon   # инструмент в разработке: карточка неактивна, вместо пояснения капсула
        self.setToolTip(f"{name}: {self.SOON.lower()}" if soon else note)
        self.fresh = False   # новый инструмент, который ещё не открывали: в углу «NEW»
        self.frozen = False  # убран с витрины «Инеем»: находится только поиском
        self.pinned = self.pin_hot = False
        self.pressed_at, self.pulling = None, False
        self.setMouseTracking(True)
        tips.own(self)   # капсула сразу, без системного прямоугольника
        if soon:
            self.setCursor(Qt.ArrowCursor)
            self.setFocusPolicy(Qt.NoFocus)

    def lean(self, to):
        if not self.soon:   # неактивная карточка не откликается на мышь
            super().lean(to)

    def mousePressEvent(self, event):
        if self.soon:
            return event.accept()
        if event.button() == Qt.LeftButton:
            self.pressed_at, self.pulling = event.position(), False
            if self.pin_rect().contains(event.position()):
                self.pin_hot = True
                return event.accept()
        super().mousePressEvent(event)

    def pin_rect(self):
        low = 7 if self.mark() else 0   # под пометкой в углу булавка чуть ниже: кружок не наезжает
        return QRectF(self.width() - 42, self.height() / 2 - 17 + low, 34, 34)

    def set_fresh(self, on):
        if on != self.fresh:
            self.fresh = on
            self.setAccessibleDescription("Новый инструмент" if on else "")
            self.update()

    def set_frozen(self, on):
        if on != self.frozen:
            self.frozen = on
            self.update()

    def mark(self):
        """Пометка в правом верхнем углу карточки."""
        return "скрыт" if self.frozen else "NEW" if self.fresh else ""

    def set_pinned(self, on):
        if on != self.pinned:
            self.pinned = on
            self.update()

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.soon:
            return
        if self.pressed_at is not None and event.buttons() & Qt.LeftButton:
            if not self.pulling and (at - self.pressed_at).manhattanLength() > 10:
                self.pulling, self.pin_hot = True, False
                self.setDown(False)
            if self.pulling:
                self.carried.emit(QPointF(self.mapToParent(at)))
            return
        hot = self.pin_rect().contains(at)
        if hot != self.pin_hot:
            self.pin_hot = hot
            self.setToolTip(("Открепить" if self.pinned else "Закрепить") if hot else self.note)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.pin_hot = False
        super().leaveEvent(event)

    def contextMenuEvent(self, event):
        if not self.soon:
            self.menu_asked.emit(event.globalPos())

    def mouseReleaseEvent(self, event):
        if self.soon:
            return event.accept()
        start, pulling, self.pressed_at, self.pulling = self.pressed_at, self.pulling, None, False
        if event.button() == Qt.LeftButton and start is not None:
            if pulling:
                self.setDown(False)
                self.lean(0)
                self.let_go.emit(QPointF(self.mapToParent(event.position())))
                return event.accept()
            if self.pin_rect().contains(start):
                if self.pin_rect().contains(event.position()):
                    self.pin_asked.emit()
                return event.accept()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self.soon:
            return event.ignore()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        if self.veiled:
            return
        p = self.canvas()
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["ac"], .06 * max(0.0, min(1.0, self.glow))))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        k = self.glow
        p.save()
        if self.soon:
            p.setOpacity(.45)   # предмет приглушён: открыть пока нечего
        p.translate(32, self.height() / 2 - 3 * k)
        p.rotate(-6 * k)
        p.scale(1 + .08 * k, 1 + .08 * k)
        draw_thing(p, self.key, QRectF(-18, -18, 36, 36))
        p.restore()
        room = self.width() - 66
        if self.soon:
            return self.paint_soon(p, room)
        shown = 1.0 if self.pinned else max(0.0, min(1.0, k))
        if shown > .02:                      # булавка: у закреплённых горит всегда, у остальных под мышкой
            box = self.pin_rect()
            if self.pin_hot:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawEllipse(box)
            p.setOpacity(shown)
            art.sign(p, "pin", art.around(QRectF(box.center().x(), box.center().y(), 0, 0), 9), T["ac" if self.pinned else "fg" if self.pin_hot else "mu"], 2.1)
            p.setOpacity(1.0)
            room -= 34
        if self.mark():
            room = min(room, self.fresh_rect().left() - 58 - 6)
            self.paint_fresh(p)
        for text, size, colour, top, bold in ((self.name, 13, "fg", -19, True),
                                              (self.note, 11, "mu", 1, False)):
            p.setFont(font(size, bold))
            p.setPen(QColor(T[colour]))
            short = p.fontMetrics().elidedText(text, Qt.ElideRight, room)
            p.drawText(QRectF(58, self.height() / 2 + top, room, 18), Qt.AlignLeft | Qt.AlignVCenter, short)

    def fresh_rect(self):
        wide = QFontMetricsF(font(8, True)).horizontalAdvance(self.mark() or "NEW") + 11
        return QRectF(self.width() - wide - 11, 8, wide, 15)

    def paint_fresh(self, p):
        """Пометка («NEW» или «скрыт») полупрозрачной капсулой в правом верхнем углу."""
        box = self.fresh_rect()
        haze = QColor(T["ac"])
        haze.setAlphaF(.17)
        p.setPen(Qt.NoPen)
        p.setBrush(haze)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setPen(QColor(T["ac"]))
        p.setFont(font(8, True))
        p.drawText(box, Qt.AlignCenter, self.mark())

    def paint_soon(self, p, room):
        """Название приглушённым цветом и под ним капсула «В разработке» в акцентном цвете."""
        mid = self.height() / 2
        p.setFont(font(13, True))
        p.setPen(QColor(T["mu"]))
        short = p.fontMetrics().elidedText(self.name, Qt.ElideRight, room)
        p.drawText(QRectF(58, mid - 20, room, 18), Qt.AlignLeft | Qt.AlignVCenter, short)
        p.setFont(font(10, True))
        wide = min(room, p.fontMetrics().horizontalAdvance(self.SOON) + 20)
        pill = QRectF(58, mid + 2, wide, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(pill, 9, 9)
        p.setPen(QColor(T.get("on", "#FFFFFF")))
        p.drawText(pill, Qt.AlignCenter, self.SOON)


class Ask(QWidget):
    """Поле внизу: найти инструмент или попросить LOVI AI.

    Пока LOVI AI не скачан, то же поле предлагает скачать его (mode "offer"), а во время
    загрузки само становится полосой: заливка светом, пауза и свечение в конце ("loading")."""

    def __init__(self, parent, attach, speak, send, fetch=None, hold=None):
        super().__init__(parent)
        from .llm import lens
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        self.attach = lens.Round("plus", "Выбрать файл", attach)
        self.input = QLineEdit()
        self.input.setPlaceholderText(self.READY)
        self.input.setAccessibleName("Что сделать")
        self.input.setFocusPolicy(Qt.ClickFocus)
        self.input.setAcceptDrops(False)
        self.input.textChanged.connect(lambda _text: self.update())
        self.mic = lens.Round("mic", "Сказать голосом", speak)
        self.go = lens.Round("send", "Отправить", send, 44, "go")
        self.fetch = lens.Capsule("Скачать", fetch, "ink", icon="load", height=40)
        self.fetch.setToolTip("Скачать LOVI AI: дальше он работает без интернета")
        self.hold = lens.Round("pause", "Пауза", hold, 40, "glass")
        for item, stretch in ((self.attach, 0), (self.input, 1), (self.mic, 0), (self.go, 0),
                              (self.fetch, 0), (self.hold, 0)):
            row.addWidget(item, stretch)
        self.mode = "ready"
        self.share, self.caption, self.left = 0.0, "", ""
        self.paused = False
        self.phase = 0.0
        self.shine = None   # 0…1: свечение по контуру, когда загрузка закончилась
        self.tick = QTimer(self)   # перелив света в заливке
        self.tick.setInterval(16)
        self.tick.timeout.connect(self.flow)
        self.glow = QVariantAnimation(self)
        self.glow.setDuration(1400)
        self.glow.setEasingCurve(QEasingCurve.OutCubic)
        self.glow.valueChanged.connect(self.glowing)
        self.glow.finished.connect(lambda: self.glowing(None))
        self.set_mode("ready")

    READY = "Вставь ссылку, брось файл или напиши, что сделать"
    OFFER = "LOVI AI ещё не скачан · найди инструмент по названию"

    FIND = "Найти инструмент или вставить ссылку"

    def set_mode(self, mode, size=""):
        """ready — всё как обычно; offer — предложить скачать; loading — идёт загрузка;
        find — только поиск инструмента (витрина: LOVI AI живёт на своей вкладке)."""
        self.mode = mode
        self.mic.setVisible(mode == "ready")
        self.go.setVisible(mode == "ready")
        self.fetch.setVisible(mode == "offer")
        self.hold.setVisible(mode == "loading")
        if size:
            self.fetch.setText(f"Скачать · {size}")
        self.input.setPlaceholderText({"ready": self.READY, "offer": self.OFFER,
                                       "find": self.FIND}.get(mode, ""))
        self.input.setAccessibleName("Найти инструмент" if mode != "ready" else "Что сделать")
        if mode == "loading" and not self.paused:
            self.tick.start()
        else:
            self.tick.stop()
        self.update()

    def progress(self, share, caption, left, paused=False):
        self.share, self.caption, self.left = max(0.0, min(1.0, share)), caption, left
        if paused != self.paused:
            self.paused = paused
            self.hold.set("play" if paused else "pause")
            tip = "Продолжить" if paused else "Пауза"
            self.hold.setToolTip(tip)
            self.hold.setAccessibleName(tip)
            self.set_mode(self.mode)
        self.update()

    def finish(self):
        """Скачалось: поле вспыхивает по контуру и становится обычным."""
        self.paused = False
        self.hold.set("pause")
        self.set_mode("ready")
        self.glow.stop()
        self.glow.setStartValue(0.0)
        self.glow.setEndValue(1.0)
        self.glow.start()

    def glowing(self, value):
        self.shine = None if value is None else float(value)
        self.update()

    def flow(self):
        self.phase = (self.phase + .016 * .55) % 1.6
        self.update()

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        if self.mode == "loading" and not self.paused:
            self.tick.start()
        super().showEvent(event)

    def paint_style(self):
        self.input.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {T['fg']}; "
            "font-size: 15px; padding: 0 4px; }")
        quiet(self.input)

    def changeEvent(self, event):
        if event.type() == QEvent.StyleChange:   # сменили тему: поле и подсказка в новых цветах
            self.paint_style()
        super().changeEvent(event)

    def paintEvent(self, _):
        from .llm import swarm
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        radius = box.height() / 2
        p.setPen(QColor(T["ac"] if self.input.hasFocus() else T["line"]))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, radius, radius)
        main = swarm.accent()
        if self.mode == "loading":
            shape = QPainterPath()
            shape.addRoundedRect(box, radius, radius)
            p.save()
            p.setClipPath(shape)
            typing = bool(self.input.text())
            edge = box.left() + box.width() * self.share
            if typing:   # человек ищет инструмент: загрузка уходит тонкой линией вниз
                fill = QRectF(box.left(), box.bottom() - 4, edge - box.left(), 4)
            else:
                fill = QRectF(box.left(), box.top(), edge - box.left(), box.height())
            light = QLinearGradient(fill.topLeft(), fill.topRight())
            for at, alpha in ((0, .08), (.7, .2), (1, .34)):
                colour = QColor(main)
                colour.setAlphaF(alpha * (.6 if self.paused else 1))
                light.setColorAt(at, colour)
            p.fillRect(fill, light)
            if not self.paused and fill.width() > 8 and not typing:   # блик бежит по жидкости
                x = fill.left() + (self.phase - .3) * fill.width()
                sheen = QLinearGradient(QPointF(x - 60, 0), QPointF(x + 60, 0))
                sheen.setColorAt(0, QColor(255, 255, 255, 0))
                sheen.setColorAt(.5, QColor(255, 255, 255, 70))
                sheen.setColorAt(1, QColor(255, 255, 255, 0))
                p.fillRect(fill, sheen)
            if fill.width() > 2 and not typing:   # тёплое свечение на кромке
                breath = .75 + .25 * math.sin(time.monotonic() * 3)
                halo = QRadialGradient(QPointF(edge, box.center().y()), 30)
                colour = QColor(main)
                colour.setAlphaF(.55 * (breath if not self.paused else .5))
                halo.setColorAt(0, colour)
                colour = QColor(main)
                colour.setAlphaF(0)
                halo.setColorAt(1, colour)
                p.fillRect(QRectF(edge - 30, box.top(), 60, box.height()), halo)
                p.setPen(QPen(main, 2))
                p.drawLine(QPointF(edge, box.top() + 10), QPointF(edge, box.bottom() - 10))
            p.restore()
            if not typing:   # подпись поверх заливки, там же, где текст поля
                spot = QRectF(self.input.geometry()).adjusted(6, 0, -4, 0)
                p.setFont(font(12, True))
                p.setPen(QColor(T["mu"]))
                right = p.fontMetrics().horizontalAdvance(self.left) + 12 if self.left else 0
                p.drawText(spot, Qt.AlignRight | Qt.AlignVCenter, self.left)
                p.setFont(font(14, True))
                p.setPen(QColor(T["fg"]))
                words = p.fontMetrics().elidedText(self.caption, Qt.ElideRight,
                                                   int(spot.width() - right))
                p.drawText(spot, Qt.AlignLeft | Qt.AlignVCenter, words)
        if self.shine is not None:   # загрузка закончилась: контур вспыхивает и гаснет
            fade = math.sin(math.pi * min(1.0, self.shine * 1.2)) if self.shine < .84 else \
                max(0.0, 1 - (self.shine - .84) / .16) * .5
            colour = QColor(main)
            colour.setAlphaF(max(0.0, min(1.0, fade)))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour, 2.5))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius - 1, radius - 1)
            wash = QColor(main)
            wash.setAlphaF(.12 * max(0.0, fade))
            p.setPen(Qt.NoPen)
            p.setBrush(wash)
            p.drawRoundedRect(box, radius, radius)
        p.end()


def plain(text):
    """Последний ответ одной строкой: без разметки и лишних пробелов."""
    text = re.sub(r"```.*?```", " ", str(text or ""), flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)   # ссылка — только её слова
    text = re.sub(r"[*_`#>|\[\]]+", "", text)
    return " ".join(text.split())


class Peek(QAbstractButton):
    """Свёрнутый разговор над полем: последний ответ LOVI AI и «Развернуть»."""

    def __init__(self, parent, slot):
        super().__init__(parent)
        self.text_now = ""
        self.setFixedHeight(48)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Развернуть разговор с LOVI AI")
        self.setToolTip("Развернуть разговор")
        self.clicked.connect(lambda _=False: slot())

    def say(self, text):
        text = plain(text)
        if text != self.text_now:
            self.text_now = text
            self.update()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        from .llm import lens
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect())
        lens.slab(p, box, box.height() / 2)
        hot = self.underMouse() or self.hasFocus()
        if hot:
            p.setPen(QPen(QColor(T["ac"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), box.height() / 2, box.height() / 2)
        draw_thing(p, "llm", QRectF(14, box.center().y() - 12, 24, 24))
        p.setFont(font(12, True))
        tail = "Развернуть"
        tail_w = p.fontMetrics().horizontalAdvance(tail) + 34
        ink = QColor(T["ac"] if hot else T["mu"])
        p.setPen(ink)
        right = QRectF(box.right() - tail_w - 12, 0, tail_w, box.height())
        p.drawText(right.adjusted(0, 0, -20, 0), Qt.AlignRight | Qt.AlignVCenter, tail)
        lens.draw(p, "up", QPointF(right.right() - 8, box.center().y()), 14, ink, 2)
        words = QRectF(48, 0, right.left() - 48 - 12, box.height())
        name = "LOVI AI: "
        p.setPen(QColor(T["fg"]))
        p.drawText(words, Qt.AlignLeft | Qt.AlignVCenter, name)
        shift = p.fontMetrics().horizontalAdvance(name)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        rest = words.adjusted(shift, 0, 0, 0)
        line = p.fontMetrics().elidedText(self.text_now or "разговор свёрнут", Qt.ElideRight,
                                          int(rest.width()))
        p.drawText(rest, Qt.AlignLeft | Qt.AlignVCenter, line)
        p.end()
