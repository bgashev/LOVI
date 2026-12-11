"""Главный экран: пять папок с предметами, инструменты строками и поле «что сделать»."""
from PySide6.QtCore import QByteArray, QEasingCurve, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLineEdit, QWidget

from .parts import font
from .widgets import T

CORAL, PEACH = "#ff5c39", "#ffb49c"


def _box(x, y, w, h, r, fill):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>'


def _dot(x, y, r, fill):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def _shape(d, fill):
    return f'<path d="{d}" fill="{fill}"/>'


def _line(d, colour=CORAL, width=3):
    return (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def things(dark, paper, hole):
    """Предмет каждого инструмента на поле 48×48 в цветах темы."""
    D, K, Q = dark, CORAL, PEACH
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
        "viewpdf": page(13, 7) + _shape("M27 7l8 8h-8z", K) + _line("M18 22h12M18 28h12M18 34h7", "#2c2825", 2.5),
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
    }


def folder_thing(key, dark):
    """То, что выглядывает из папки (поле 100×66)."""
    K, Q, W = CORAL, PEACH, "#fffdf9"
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
    body = things(obj_colour(), paper, T["card"])[key]
    renderer(body, "48 48").render(p, box)


class Lively(QAbstractButton):
    """Кнопка с плавным откликом на мышь и клавиатуру."""

    def __init__(self, key, name, parent):
        super().__init__(parent)
        self.key, self.name = key, name
        self.glow = 0.0
        self.home = None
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
        self.lean(1 if self.hasFocus() else 0)

    def focusInEvent(self, event):
        self.lean(1)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.lean(0)
        super().focusOutEvent(event)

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
        back = mix(T["soft"], T["mu"], .18)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(QRectF(0, 4, 56, 30), 12, 12)
        p.drawRoundedRect(QRectF(0, 18, 126, 90), 14, 14)
        p.drawRect(QRectF(0, 16, 14, 18))  # левая грань без стыка ушка с корпусом
        renderer(folder_thing(self.key, obj_colour()), "100 66").render(
            p, QRectF(13, 12 - 24 * self.glow, 100, 66))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 14))
        p.drawRoundedRect(QRectF(0, 53, 126, 54), 14, 14)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(0, 56, 126, 52), 14, 14)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QRectF(0, 118, 126, 24), Qt.AlignCenter, self.name)


class Row(Lively):
    """Инструмент строкой: предмет слева, название и пояснение справа."""

    def __init__(self, key, name, note, parent):
        super().__init__(key, name, parent)
        self.note = note
        self.setToolTip(note)

    def paintEvent(self, _):
        p = self.canvas()
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["ac"], .06 * max(0.0, min(1.0, self.glow))))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        k = self.glow
        p.save()
        p.translate(32, self.height() / 2 - 3 * k)
        p.rotate(-6 * k)
        p.scale(1 + .08 * k, 1 + .08 * k)
        draw_thing(p, self.key, QRectF(-18, -18, 36, 36))
        p.restore()
        room = self.width() - 66
        for text, size, colour, top, bold in ((self.name, 13, "fg", -19, True),
                                              (self.note, 11, "mu", 1, False)):
            p.setFont(font(size, bold))
            p.setPen(QColor(T[colour]))
            short = p.fontMetrics().elidedText(text, Qt.ElideRight, room)
            p.drawText(QRectF(58, self.height() / 2 + top, room, 18), Qt.AlignLeft | Qt.AlignVCenter, short)


class Ask(QWidget):
    """Поле внизу: найти инструмент или попросить LOVI AI."""

    def __init__(self, parent, attach, speak, send):
        super().__init__(parent)
        from .llm import lens
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        self.attach = lens.Round("plus", "Выбрать файл", attach)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Вставь ссылку, брось файл или напиши, что сделать")
        self.input.setAccessibleName("Что сделать")
        self.input.setFocusPolicy(Qt.ClickFocus)
        self.input.setAcceptDrops(False)
        self.mic = lens.Round("mic", "Сказать голосом", speak)
        self.go = lens.Round("send", "Отправить", send, 44, "go")
        for item, stretch in ((self.attach, 0), (self.input, 1), (self.mic, 0), (self.go, 0)):
            row.addWidget(item, stretch)

    def paint_style(self):
        self.input.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {T['fg']}; "
            "font-size: 15px; padding: 0 4px; }")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(T["ac"] if self.input.hasFocus() else T["line"]))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 30, 30)
