"""Правая половина окна входа: рой, который иногда складывается в то, что умеет программа,
и едва заметный узор из тех же значков позади него."""
import math
import time

from PySide6.QtCore import QByteArray, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .. import typeface
from ..llm.swarm import paint_halo
from ..widgets import T, window_shape
from . import face

SIGNS = {
    "study": '<path d="M12 4l10 5-10 5L2 9z"/><path d="M6 11.5V16c1.5 1.7 3.7 2.6 6 2.6s4.5-.9 6-2.6v-4.5"/><path d="M22 9v6"/>',
    "x": '<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>',
    "user": '<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4.5 20c.8-3.6 3.8-5.5 7.5-5.5s6.7 1.900 7.5 5.5"/>',
    "mail": '<rect x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path d="M4.500 8l7.500 5.500L19.500 8"/>',
    "lock": '<rect x="5" y="10.500" width="14" height="9.500" rx="2.500"/><path d="M8 10.500V8a4 4 0 0 1 8 0v2.500"/>',
    "eye": '<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/>',
    "hide": '<path d="M4 4l16 16M9.900 5.700A9.600 9.600 0 0 1 12 5.500c6 0 9.500 6.500 9.500 6.500a17 17 0 0 1-3 3.700M6.500 7.500A16.500 16.500 0 0 0 2.500 12S6 18.500 12 18.500c1.600 0 3-.4 4.200-1.100"/>',
    "paste": '<path d="M9 4.500h6v3H9zM9 6H7a2 2 0 0 0-2 2v10.500a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-2"/>',
    "again": '<path d="M19.500 12a7.500 7.500 0 1 1-2.300-5.400M19.500 4v4h-4"/>',
    "folder": '<path d="M4 7.500a2 2 0 0 1 2-2h3.500l2 2.200H18a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
    "open": '<path d="M13.500 5H19v5.500M19 5l-7.500 7.500M10 6H7a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2v-3"/>',
    "load": '<path d="M12 4v11M7 10.500l5 5 5-5M5 20h14"/>',
    "photo": '<rect x="4" y="4.500" width="16" height="15" rx="3"/><circle cx="9" cy="9.500" r="1.600"/><path d="M4.500 17l4.500-4.500 3.500 3.500 2.500-2.500 4.500 4"/>',
    "mic": '<rect x="9" y="3.500" width="6" height="10.500" rx="3"/><path d="M6 11.500a6 6 0 0 0 12 0M12 17.500v3"/>',
    "note": '<path d="M9 17.500V6l10-2v11.500"/><circle cx="6.500" cy="17.500" r="2.500"/><circle cx="16.500" cy="15.500" r="2.500"/>',
    "sheet": '<path d="M14 3.500H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8.500zM14 3.500v5h5"/>',
    "sound": '<path d="M4 10.500v3M8 7v10M12 4v16M16 8v8M20 10.500v3"/>',
    "edit": '<path d="M4 20h4L19 9a2.100 2.100 0 0 0-3-3L5 17zM14.500 7.500l3 3"/>',
    "power": '<path d="M12 4v7M7.500 6.500a7.500 7.500 0 1 0 9 0"/>',
    "trash": '<path d="M4.500 7h15M9.500 7V4.500h5V7M6.500 7l1 12.500h9l1-12.500M10 11v5M14 11v5"/>',
    "face": '<circle cx="12" cy="12" r="8.500"/><path d="M9 9.500v1M15 9.500v1M8.500 14.500c1 1.400 2.200 2 3.500 2s2.500-.6 3.500-2"/>',
    "key": '<circle cx="8" cy="15.500" r="4.500"/><path d="M11.200 12.300L19.500 4M16 7.500l3 3"/>',
    "back": '<path d="M19 12H5.500M11 6l-6 6 6 6"/>',
    "spark": '<path d="M12 4l1.900 5.600L19.500 11.500l-5.600 1.900L12 19l-1.900-5.600L4.500 11.500l5.600-1.900z"/>',
}
# во что складывается рой и что при этом написано
SKILLS = (("load", "Скачать видео"), ("photo", "Убрать фон с фото"), ("mic", "Отделить голос"),
          ("note", "Распознать ноты"), ("sheet", "Собрать PDF"), ("sound", "Аудиоредактор"))
REST, SHOW = 4.6, 3.8   # секунд: спокойная сфера, затем фигура
STEP = 58               # шаг узора
TOP, EDGE = 58, 14      # отступы плашки от краёв окна
_kept = {}


def sign(p, name, rect, colour, width=1.9):
    """Значок линией; картинка запоминается."""
    colour = QColor(colour)
    size = max(8, round(rect.width()))
    key = (name, colour.name(QColor.HexArgb), size, width)
    if key not in _kept:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{colour.name()}" stroke-opacity="{colour.alphaF():.3f}" stroke-width="{width}" '
               f'stroke-linecap="round" stroke-linejoin="round">{SIGNS[name]}</svg>')
        image = QImage(size * 3, size * 3, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        q = QPainter(image)
        q.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(q)
        q.end()
        if len(_kept) > 200:
            _kept.clear()
        _kept[key] = image
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(rect, _kept[key])
    p.restore()


def panel(width, height) -> QRect:
    """Плашка роя: в узком окне она ужимается раньше полей."""
    left = max(24, round(width * .055))
    form = min(372, max(300, round(width * .43)))
    x = left + form + left
    return QRect(x, TOP, width - EDGE - x, height - TOP - EDGE)


def column(width):
    """Левый край и ширина колонки с формой."""
    left = max(24, round(width * .055))
    return left, min(372, max(300, round(width * .43)))


def seat(width, height):
    """Центр и радиус роя."""
    box = panel(width, height)
    return QPointF(box.center().x() + .5, box.y() + box.height() * .45), min(118.0, box.width() * .27)


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class Half:
    """Состояние правой половины: что показано сейчас и насколько."""

    def __init__(self):
        self.born = time.monotonic()
        self.key, self.back = None, None
        self.quiet = False      # рой уходит в чат: больше ни во что не складываемся

    def now(self):
        """(номер умения, показано 0…1): 0 — просто сфера."""
        t = time.monotonic() - self.born
        turn, at = divmod(t, REST + SHOW)
        number = int(turn) % len(SKILLS)
        at -= REST
        if self.quiet:
            return number, 0.0
        return number, 0.0 if at < 0 else ease(at / .7) * ease((SHOW - at) / .5)

    def shape(self) -> str:
        t = (time.monotonic() - self.born) % (REST + SHOW)
        return "file:" + SKILLS[self.now()[0]][0] if t >= REST and not self.quiet else ""

    # --- узор -----------------------------------------------------------------
    @staticmethod
    def spots(box, centre, radius):
        """Где стоят значки: (название, x, y, заметность 0…1)."""
        made = []
        rows = math.ceil(box.height() / STEP) + 1
        cells = math.ceil(box.width() / STEP) + 2
        for r in range(rows):
            for c in range(cells):
                x = box.x() + (c - .25 + (r % 2) * .5) * STEP
                y = box.y() + (r + .45) * STEP
                if not (box.x() + 14 < x < box.right() - 14 and y > box.y() + 14):
                    continue
                far = math.hypot(x - centre.x(), y - centre.y())
                seen = ease((far - radius * 1.3) / (radius * 1.1))
                seen *= ease((box.bottom() - 20 - y) / 110)   # к подписи внизу узор сходит на нет
                if seen > .04:
                    made.append((SKILLS[(c * 2 + r * 5) % len(SKILLS)][0], x, y, seen))
        return made

    def _still(self, size, ratio):
        """Фон плашки с узором: рисуется один раз на размер и тему."""
        key = (size.width(), size.height(), ratio, T["ac"], T["card"], T["fg"])
        if key != self.key:
            box = panel(size.width(), size.height())
            back = QPixmap(box.size() * ratio)
            back.setDevicePixelRatio(ratio)
            back.fill(Qt.transparent)
            p = QPainter(back)
            p.setRenderHint(QPainter.Antialiasing)
            fill = QLinearGradient(0, 0, 0, box.height())
            fill.setColorAt(0, face.pastel(T["ac"], .07))
            fill.setColorAt(1, face.pastel(T["ac"], .30))
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(0, 0, box.width(), box.height()), 22, 22)
            centre, radius = seat(size.width(), size.height())
            self.marks = self.spots(box, centre, radius)
            for name, x, y, seen in self.marks:
                p.setOpacity(seen * .11)
                sign(p, name, QRectF(x - box.x() - 9, y - box.y() - 9, 18, 18), T["fg"], 1.7)
            p.end()
            self.key, self.back = key, back
        return self.back

    # --- кадр -----------------------------------------------------------------
    def paint(self, p, size, ratio, cloud=None):
        """Плашка целиком; cloud=None — без роя (он уже летит в чат)."""
        box = panel(size.width(), size.height())
        p.drawPixmap(box.topLeft(), self._still(size, ratio))
        number, share = self.now()
        name, words = SKILLS[number]
        base = p.opacity()
        if share > .01:
            for mark, x, y, seen in self.marks:
                if mark == name:
                    p.setOpacity(base * share * seen * .42)
                    sign(p, mark, QRectF(x - 9, y - 9, 18, 18), T["ac"], 1.7)
            p.setOpacity(base)
        if cloud is not None:
            centre, radius = seat(size.width(), size.height())
            paint_halo(p, centre, radius * 104 / 72)
            cloud.paint(p, centre, radius, math.sqrt(radius / 72))
        if share > .01:
            p.setOpacity(base * share)
            p.setFont(typeface.display(18 if box.width() > 300 else 15))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(box.x(), box.bottom() - 74 + 8 * (1 - share), box.width(), 40),
                       Qt.AlignCenter, words)
        p.setOpacity(base)


def head(p, left, second="ID"):
    """Название в шапке."""
    from PySide6.QtGui import QFont, QFontMetricsF
    font = typeface.logo(17, QFont.ExtraBold)
    p.setFont(font)
    p.setPen(QColor(T["fg"]))
    p.drawText(QPointF(left, 34), "LOVI")
    p.setPen(QColor(T["ac"]))
    p.drawText(QPointF(left + QFontMetricsF(font).horizontalAdvance("LOVI "), 34), second)


def ground(p, rect):
    p.setClipPath(window_shape(rect))
    p.fillRect(rect, QColor(T["bg"]))
