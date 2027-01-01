"""Значки и мелкие кисти «Messenger»."""
from PySide6.QtCore import QByteArray, QEasingCurve, QRectF, QVariantAnimation, Qt, Signal
from PySide6.QtGui import QPen, QPainter, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect

from ..studio import text
from ..toolparts import painter
from ..widgets import T

PATHS = {
    "lap": '<rect x="5" y="5" width="14" height="10" rx="2"/><path d="M3 19h18"/>',
    "desk": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M9 20h6M12 16v4"/>',
    "clip": '<path d="M20 11l-8 8a5 5 0 01-7-7l9-9a3.3 3.3 0 015 5l-9 9a1.7 1.7 0 01-2.4-2.4L15 7"/>',
    "photo": '<rect x="4" y="5" width="16" height="14" rx="3"/><circle cx="9" cy="10" r="1.4"/><path d="M5 17l5-4 3 2.5 3-3 3 3"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "lock": '<path d="M8 11V8a4 4 0 018 0v3"/><rect x="5" y="11" width="14" height="9" rx="3"/>',
    "play": '<path d="M8 5l11 7-11 7z"/>', "pause": '<path d="M8 5v14M16 5v14"/>',
    "check": '<path d="M5 13l4 4 10-11"/>', "checks": '<path d="M3 13l4 4 7-9M12 17l9-10"/>',
    "timer": '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.5 2M9.500 2.500h5"/>',
    "speak": '<path d="M4 9.5h3.500L12 5.500v13l-4.500-4H4z"/><path d="M15.500 9a4 4 0 010 6M18 6.500a8 8 0 010 11"/>',
    "pushpin": '<path d="M9 3h6l-1 6 3.500 3.500V15h-11v-2.500L10 9zM12 15v6"/>',
    "mute": '<path d="M6 17v-6a6 6 0 019-5.200M18 11v6l2 1H8M10 21h4M3 3l18 18"/>',
    "more": '<path d="M5 12h.01M12 12h.01M19 12h.01"/>',
    "down": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "smile": '<circle cx="12" cy="12" r="9"/><path d="M8 14a5 5 0 008 0M9 9.5v.01M15 9.5v.01"/>',
    "lift": '<path d="M6 14l6-6 6 6"/>',
    "scissors": '<circle cx="6" cy="7" r="2.6"/><circle cx="6" cy="17" r="2.6"/><path d="M8.2 8.6L20 17M8.2 15.4L20 7"/>',
    "poll": '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M3 20a6 6 0 0112 0M16 5a3.5 3.5 0 010 7M17 14.5a6 6 0 014 5.5"/>',
    "knock": '<path d="M6 16v-5a6 6 0 0112 0v5l1.500 2h-15zM10 21h4M2.500 9a8 8 0 012.500-5M21.500 9a8 8 0 00-2.500-5"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "folder": '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
    "sticker": '<path d="M12 3a9 9 0 109 9c0-.6-.4-1-1-1h-3a6 6 0 01-6-6V4c0-.6-.4-1-1-1z" transform="rotate(90 12 12)"/><path d="M8.500 14.500a4.500 4.500 0 007 0M9 9.500h.01M15 9.500h.01"/>',
    "back": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "reply": '<path d="M9 7L4 12l5 5M4 12h9a7 7 0 017 7v1"/>',
    "eyeoff": '<path d="M3 3l18 18M10.6 5.2A10 10 0 0121 12a13 13 0 01-2.4 3.2M6.5 6.6A13 13 0 003 12s3.2 7 9 7a9 9 0 003.8-.8M9.9 10a3 3 0 004.1 4.1"/>',
    "tune": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2.2"/><circle cx="10" cy="17" r="2.2"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0116 0"/>',
    "eye": '<path d="M3 12s3.2-7 9-7 9 7 9 7-3.2 7-9 7-9-7-9-7z"/><circle cx="12" cy="12" r="2.6"/>',
    "dots": '<path d="M21 12a8 8 0 01-11.5 7.2L4 20l1-4.6A8 8 0 1121 12z"/><path d="M8.5 12h.01M12.5 12h.01M16.5 12h.01"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2.5"/><path d="M15 9V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7a2 2 0 002 2h3"/>',
    "pencil": '<path d="M4 20h4L19 9a2.8 2.8 0 00-4-4L4 16zM13.5 6.5l4 4"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.3-4.3"/>',
    "out": '<path d="M14 5h5v5M19 5l-8 8M18 14v5H5V6h5"/>',
    "doc": '<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="2"/><rect x="13" y="4" width="7" height="7" rx="2"/><rect x="4" y="13" width="7" height="7" rx="2"/><rect x="13" y="13" width="7" height="7" rx="2"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4"/>',
    "wave": '<path d="M4 10v4M8 6v12M12 9v6M16 4v16M20 10v4"/>',
    "pin": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0113 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.4"/>',
    "wand": '<path d="M4 20l11-11M14 5l1-2 1 2 2 1-2 1-1 2-1-2-2-1zM19 12l.7-1.5.8 1.500 1.5.7-1.500.8-.8 1.500-.7-1.500-1.500-.8z"/>',
    "grow": '<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>',
    "shrink": '<path d="M20 10h-6V4M14 10l7-7M4 14h6v6M10 14l-7 7"/>',
    "vector": '<path d="M5 19C7 9 17 9 19 19"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="19" r="2"/><circle cx="12" cy="7" r="2"/><path d="M4 7h6M14 7h6"/>',
    "feather": '<path d="M20 4C10 4 6 10 6 18M4 20l8-8M8 15h6l3-3h-5l3-3h4"/>',
    "totext": '<path d="M4 6h16M4 11h16M4 16h10"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M3.500 6l1 1 2-2M3.500 12l1 1 2-2M3.500 18l1 1 2-2"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "disk": '<path d="M12 3a9 9 0 109 9h-9z"/><path d="M15 3.500A9 9 0 0120.500 9H15z"/>',
    "wifi": '<path d="M4 9a12 12 0 0116 0M7 13a7.5 7.5 0 0110 0M10 17a3 3 0 014 0"/>',
    "redo": '<path d="M20 11a8 8 0 10-2.3 6.3M20 5v6h-6"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 019.5 4 8.5 8.5 0 1020 14.5z"/>',
    "note": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "leaf": '<path d="M5 19c0-9 5-14 15-14 0 10-5 15-14 14zM5 19l8-8"/>',
    "bolt": '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
    "heart": '<path d="M12 20s-8-5-8-11a4.5 4.5 0 018-2.5A4.5 4.5 0 0120 9c0 6-8 11-8 11z"/>',
    "star": '<path d="M12 3l2.7 5.8 6.3.7-4.7 4.3 1.3 6.2L12 16.8 6.4 20l1.3-6.2L3 9.5l6.3-.7z"/>',
    "drop": '<path d="M12 3s7 7.5 7 12a7 7 0 01-14 0c0-4.500 7-12 7-12z"/>',
    "sun": '<circle cx="12" cy="12" r="4.500"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>',
    "cup": '<path d="M5 9h12v5a6 6 0 01-12 0zM17 10h1.500a2.500 2.500 0 010 5H17M8 3v3M12 3v3"/>',
    "key": '<circle cx="8" cy="8" r="4.500"/><path d="M11 11l9 9M16 16l2.500-2.500"/>',
    "fish": '<path d="M3 12c4-6 11-6 15 0-4 6-11 6-15 0zM18 12l3-4v8z"/>',
    "tree": '<path d="M12 3l6 8h-3l4 6H5l4-6H6zM12 17v4"/>',
    "film": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9l5 3-5 3z"/>',
    "bell": '<path d="M6 17V11a6 6 0 0112 0v6l2 1H4zM10 21h4"/>',
    "cube": '<path d="M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9"/>',
    "kite": '<path d="M12 3l7 7-7 9-7-9zM12 3v16M5 10h14"/>',
}
SYMBOLS = ("moon", "note", "leaf", "bolt", "heart", "star", "drop", "sun",
           "cup", "key", "fish", "tree", "bell", "cube", "kite", "wifi")
TINTS = ("#FF6B4A", "#43BC88", "#6AA8FF", "#E7B43C")
_made = {}


def icon(p, name, box, color, width=1.9, fill=False):
    color = QColor(color)
    key = (name, color.name(), width, fill)
    if key not in _made:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color.name() if fill else "none"}" '
               f'stroke="{color.name()}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">'
               f'{PATHS.get(name) or PATHS["doc"]}</svg>')   # нет значка: ошибка в краске роняет всё окно
        _made[key] = QSvgRenderer(QByteArray(svg.encode()))
    _made[key].render(p, QRectF(box))


def square(center_x, center_y, side):
    return QRectF(center_x - side / 2, center_y - side / 2, side, side)


def mix(first, second, share):
    a, b = QColor(first), QColor(second)
    return QColor(*(round(x + (y - x) * share) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


# значки строк в меню «Messenger»: по названию
MENU = {"Загрузить переписку": "down", "Файл с компьютера": "clip", "Статья": "doc", "Инструмент LOVI": "grid", "Ответить": "reply",
        "Показать спойлер": "eye", "Читать": "doc", "Копировать": "copy", "Прослушать": "speak", "Остановить": "x",
        "Показать в папке": "folder", "Пометить на фото": "pin", "Убрать фон": "wand", "Увеличить ×2": "grow", "Увеличить ×4": "grow", "В вектор": "vector", "В текст": "totext", "Чек-лист": "list", "Комментировать видео": "timer", "Видео или звук с правками": "film", "Комментировать звук": "speak", "Фото": "photo", "Опрос": "poll", "Выйти из группы": "out", "Обои чата": "photo", "Изменить": "pencil", "Переслать": "out", "Выбрать": "checks", "Тук-тук": "knock", "Исчезающие сообщения": "timer", "Выключить уведомления": "mute", "Включить уведомления": "bell", "Значки шифрования": "lock", "Тихо или с таймером": "mute", "Без звука": "mute", "Вернуть звук": "bell", "Без таймера": "x", "Исчезнет через 10 секунд": "timer", "Исчезнет через минуту": "timer", "Исчезнет через час": "timer", "Исчезнет через сутки": "timer", "Закрепить у себя": "pushpin", "Закрепить у обоих": "pushpin", "Открепить": "x", "Открепить у себя": "x", "Открепить у обоих": "x", "Спойлер": "eyeoff", "Убрать спойлер": "eye", "Отправить голосом": "speak", "Удалить у себя": "trash", "Удалить у обоих": "trash"}


def span(words):
    """Значок «часы с числом»: 10с, 1м, 1ч, 1д — чтобы сроки не выглядели одинаково."""
    def paint(p, box, colour):
        box = QRectF(box)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(colour), 1.4))
        p.drawEllipse(box.adjusted(-1, -1, 1, 1))
        font = p.font()
        font.setPixelSize(max(7, round(box.height() * (.5 if len(words) < 3 else .42))))
        font.setBold(True)
        p.setFont(font)
        p.drawText(box.adjusted(-2, -1, 2, 1), Qt.AlignCenter, words)
        p.restore()
    return paint


SPANS = {10: "10с", 60: "1м", 3600: "1ч", 86400: "1д"}


def sign(name):
    return lambda p, box, colour: icon(p, name, box, colour)


def signed(entries, other="timer"):
    """Пункты меню со значками: у меню программы третьим идёт рисунок."""
    return [entry if len(entry) > 2 else (*entry, sign(MENU.get(entry[0], other))) for entry in entries]


class Round(QAbstractButton):
    """Круглая кнопка со значком; с подписью — капсула по размеру текста."""
    hovered = Signal()
    corner = None                      # None — капсула; число — прямоугольник с таким скруглением
    keyed = False                      # кольцо фокуса — только когда ходят клавиатурой

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def __init__(self, parent, glyph, name, slot, side=36, fill=None, ink=None, label=""):
        super().__init__(parent)
        self.glyph, self.fill, self.ink, self.label = glyph, fill, ink, label
        self.alpha = 1.0
        self.setAccessibleName(name)
        self.setToolTip(name if not label else "")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(side)
        if label:
            from ..studio import face
            from PySide6.QtGui import QFontMetrics
            self.setFixedWidth(QFontMetrics(face(12, 700)).horizontalAdvance(label) + (44 if glyph else 28))
        else:
            self.setFixedWidth(side)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.alpha)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        fill = QColor(T.get(self.fill or "soft", self.fill))     # ключ темы или сам цвет
        if self.underMouse():
            fill = fill.lighter(112) if fill.lightness() < 160 else fill.darker(105)
        p.setPen(QColor(T["ac"]) if self.keyed and self.hasFocus() else Qt.NoPen)
        p.setBrush(fill)
        radius = box.height() / 2 if self.corner is None else self.corner
        p.drawRoundedRect(box, radius, radius)
        ink = T.get(self.ink or "fg", self.ink)
        if not self.label:
            icon(p, self.glyph, square(box.center().x(), box.center().y(), box.height() * .5), ink)
            return
        left = 14
        if self.glyph:
            icon(p, self.glyph, square(20, box.center().y(), 15), ink)
            left = 32
        text(p, QRectF(left, 0, self.width() - left - 10, self.height()), self.label, 12, ink, 700,
             align=Qt.AlignVCenter | (Qt.AlignLeft if self.glyph else Qt.AlignHCenter))


def appear(widget, rise=14, ms=220):
    """Окно не выскакивает, а всплывает: проявляется и чуть поднимается на место."""
    home = widget.pos()
    veil = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(veil)
    veil.setOpacity(0.0)
    move = QVariantAnimation(widget)
    move.setDuration(ms)
    move.setStartValue(0.0)
    move.setEndValue(1.0)
    move.setEasingCurve(QEasingCurve.OutCubic)

    def step(value):
        veil.setOpacity(value)
        widget.move(home.x(), home.y() + round(rise * (1 - value)))

    move.valueChanged.connect(step)
    move.finished.connect(lambda: widget.setGraphicsEffect(None))
    move.start(QVariantAnimation.DeleteWhenStopped)
