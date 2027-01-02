"""Как ролик выглядит внутри Instagram, TikTok и Shorts: чужие кнопки поверх кадра и граница безопасной зоны."""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, animate, reduced_motion
from .fader import Fader
from .theme import dark, strict

art.PATHS.update({
    "cut:heart": "M12 20s-8-4.800-8-10.600A4.400 4.400 0 0 1 12 6.800a4.400 4.400 0 0 1 8 2.600C20 15.200 12 20 12 20z",
    "cut:talk": "M12 4a8 8 0 1 1-3.800 15L4 20l1-4.200A8 8 0 0 1 12 4z",
    "cut:fly": "M20 4L4 10.500l6.500 3L13.500 20zM20 4L10.500 13.500",
    "cut:keep": "M7 4h10v16l-5-4-5 4z",
    "cut:like": "M4 11h3v9H4zM7 11l4-7c1.800 0 2.500 1.200 2.200 2.800L12.700 10H18a2 2 0 0 1 2 2.300l-1 6a2 2 0 0 1-2 1.700H7",
    "cut:nope": "M4 13h3V4H4zM7 13l4 7c1.800 0 2.500-1.200 2.200-2.800L12.700 14H18a2 2 0 0 0 2-2.300l-1-6A2 2 0 0 0 17 4H7",
    "cut:again": "M5 10V8a2 2 0 0 1 2-2h11M15 3l3 3-3 3M19 14v2a2 2 0 0 1-2 2H6M9 21l-3-3 3-3",
    "cut:toss": "M13 5l7 6.500-7 6.500v-4c-5 0-7.500 1.500-9 4.500 0-6 3-9.500 9-9.500z",
    "cut:look": "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12M15.500 15.500L20 20",
    "cut:lens": "M4 8a2 2 0 0 1 2-2h2l1.500-2h5L16 6h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM12 9a3.500 3.500 0 1 0 0 7 3.500 3.500 0 1 0 0-7",
    "cut:dots": "M5.500 12h.1M12 12h.1M18.500 12h.1",
    "cut:note": "M9 17V6l9-2v11M9 17a2.500 2.500 0 1 1-2.500-2.500A2.500 2.500 0 0 1 9 17M18 15a2.500 2.500 0 1 1-2.500-2.500A2.500 2.500 0 0 1 18 15",
})
# отступы безопасной зоны в точках кадра 1080×1920: сверху, справа, снизу, слева. Берём с запасом, под длинную подпись
APPS = (("insta", "Instagram", (220, 130, 420, 60)), ("tiktok", "TikTok", (140, 140, 400, 60)), ("shorts", "Shorts", (200, 150, 420, 50)))
NAMES = {key: name for key, name, _ in APPS}
DEFAULT = {"app": "insta", "power": 60}
WHITE = "#FFFFFF"


def clean(kept):
    """Сохранённый выбор, что бы ни лежало в настройках."""
    kept = kept if isinstance(kept, dict) else {}
    app, power = kept.get("app"), kept.get("power")
    return {"app": app if app in NAMES else DEFAULT["app"], "power": max(10, min(100, power)) if isinstance(power, int) else DEFAULT["power"]}


def upright(size):
    return size[0] * 3 <= size[1] * 2


class _Screen:
    """Чужой экран в точках телефона шириной 390, поверх прямоугольника кадра."""

    def __init__(self, p, c):
        self.p, self.c, self.k = p, c, c.width() / 390
        self.high = c.height() / self.k

    def box(self, x, y, w, h):
        return QRectF(self.c.x() + x * self.k, self.c.y() + y * self.k, w * self.k, h * self.k)

    def icon(self, name, x, y, size=28, width=1.9):
        box = self.box(x - size / 2, y - size / 2, size, size)
        art.sign(self.p, name, box.translated(0, self.k), QColor(0, 0, 0, 90), width)
        art.sign(self.p, name, box, WHITE, width)

    def words(self, value, x, y, size=13, weight=600, align=Qt.AlignLeft, wide=300, colour=WHITE):
        left = x if align == Qt.AlignLeft else x - wide / 2 if align == Qt.AlignHCenter else x - wide
        box = self.box(left, y - size, wide, size * 2)
        if colour == WHITE:
            text(self.p, box.translated(0, self.k), value, size * self.k, QColor(0, 0, 0, 110), weight, align=align | Qt.AlignVCenter)
        text(self.p, box, value, size * self.k, colour, weight, align=align | Qt.AlignVCenter)

    def disc(self, x, y, size, colour=QColor(255, 255, 255, 225), edge=None):
        self.p.setPen(QPen(QColor(edge), 1.6 * self.k) if edge else Qt.NoPen)
        self.p.setBrush(QColor(colour))
        self.p.drawEllipse(self.box(x - size / 2, y - size / 2, size, size))

    def pill(self, x, y, w, h, fill=None, edge=None, corner=None):
        self.p.setPen(QPen(QColor(edge), 1.2 * self.k) if edge else Qt.NoPen)
        self.p.setBrush(QColor(fill) if fill is not None else Qt.NoBrush)
        r = (h / 2 if corner is None else corner) * self.k
        self.p.drawRoundedRect(self.box(x, y, w, h), r, r)

    def person(self, x, y, size):
        self.disc(x, y, size, QColor(210, 210, 216, 235))
        self.p.setBrush(QColor(120, 120, 128))
        self.p.drawEllipse(self.box(x - size * .16, y - size * .28, size * .32, size * .32))
        self.p.drawChord(self.box(x - size * .3, y + size * .08, size * .6, size * .56), 0, 180 * 16)


def _insta(s):
    h = s.high
    s.words("Reels", 18, 34, 21, 700)
    s.icon("cut:lens", 362, 34)
    for n, (icon, count) in enumerate((("cut:heart", "12,4 тыс."), ("cut:talk", "318"), ("cut:again", "96"), ("cut:fly", "1 052"), ("cut:dots", ""))):
        y = h - 322 + n * 55
        s.icon(icon, 362, y)
        if count:
            s.words(count, 362, y + 23, 10.5, 600, Qt.AlignHCenter, 64)
    s.pill(349, h - 52, 26, 26, QColor(210, 210, 216, 235), WHITE, 6)
    s.icon("cut:note", 362, h - 39, 14)
    s.person(34, h - 96, 34)
    s.words("vash_akkaunt", 60, h - 96, 13.5, 700)
    s.pill(164, h - 109, 92, 26, None, QColor(255, 255, 255, 220), 8)
    s.words("Подписаться", 210, h - 96, 12, 600, Qt.AlignHCenter, 92)
    s.words("Подпись к ролику в одну строку…", 18, h - 62, 13, 500)
    s.pill(16, h - 42, 176, 24, QColor(0, 0, 0, 90))
    s.icon("cut:note", 30, h - 30, 13)
    s.words("Оригинальное аудио", 42, h - 30, 11.5, 600)


def _tiktok(s):
    h = s.high
    s.words("Подписки", 150, 36, 15.5, 600, Qt.AlignHCenter, 110)
    s.words("Для вас", 240, 36, 15.5, 700, Qt.AlignHCenter, 90)
    s.pill(227, 50, 26, 2.6, WHITE)
    s.icon("cut:look", 362, 36, 26)
    s.person(360, h - 388, 46)
    s.disc(360, h - 364, 20, "#FE2C55")
    art.sign(s.p, "cut:plus", s.box(353, h - 371, 14, 14), WHITE, 3)
    for n, (icon, count) in enumerate((("cut:heart", "48,2 тыс."), ("cut:talk", "902"), ("cut:keep", "3 117"), ("cut:toss", "640"))):
        y = h - 318 + n * 60
        s.icon(icon, 360, y, 34, 2.1)
        s.words(count, 360, y + 27, 11, 600, Qt.AlignHCenter, 64)
    s.disc(360, h - 50, 42, QColor(24, 24, 26, 235), QColor(70, 70, 76))
    s.person(360, h - 50, 22)
    s.words("vash_akkaunt", 16, h - 118, 15.5, 700)
    s.words("Подпись к ролику, которая легко", 16, h - 93, 13.5, 500)
    s.words("занимает две строки  #хэштег", 16, h - 74, 13.5, 500)
    s.icon("cut:note", 24, h - 46, 15)
    s.words("оригинальный звук", 38, h - 46, 13, 500)


def _shorts(s):
    h = s.high
    s.icon("cut:look", 318, 36, 26)
    s.icon("cut:dots", 362, 36, 26, 3)
    for n, (icon, word) in enumerate((("cut:like", "27 тыс."), ("cut:nope", "Не нравится"), ("cut:talk", "412"), ("cut:toss", "Поделиться"), ("cut:again", "Ремикс"))):
        y = h - 372 + n * 66
        s.disc(360, y, 44, QColor(0, 0, 0, 76))
        s.icon(icon, 360, y, 25)
        s.words(word, 357, y + 31, 9.5, 600, Qt.AlignHCenter, 66)
    s.pill(341, h - 50, 38, 38, QColor(210, 210, 216, 235), None, 8)
    s.icon("cut:note", 360, h - 31, 18)
    s.person(34, h - 92, 34)
    s.words("@vash_kanal", 60, h - 92, 13.5, 600)
    s.pill(156, h - 107, 104, 30, WHITE)
    s.words("Подписаться", 208, h - 92, 12, 700, Qt.AlignHCenter, 104, "#0F0F0F")
    s.words("Название ролика, обычно до двух строк", 18, h - 56, 13.5, 500, wide=290)
    s.icon("cut:note", 25, h - 28, 13)
    s.words("Звук из ролика", 37, h - 28, 12, 500)


DRAW = {"insta": _insta, "tiktok": _tiktok, "shorts": _shorts}


def safe(c, app):
    top, right, bottom, left = next(row[2] for row in APPS if row[0] == app)
    return c.adjusted(c.width() * left / 1080, c.height() * top / 1920, -c.width() * right / 1080, -c.height() * bottom / 1920)


def paint(p, c, size, app, power):
    """Слой поверх кадра c. power: 0…1, насколько он заметен. Не вертикальный ролик — только поля по 5%."""
    p.save()
    p.setClipRect(c, Qt.IntersectClip)
    p.setRenderHint(QPainter.Antialiasing)
    p.setOpacity(p.opacity() * max(0.0, min(1.0, power)))
    if not upright(size):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 220), 1, Qt.DashLine))
        p.drawRect(c.adjusted(c.width() * .05, c.height() * .05, -c.width() * .05, -c.height() * .05))
        return p.restore()
    inner = safe(c, app)
    for top, bottom, strong in ((c.top(), inner.top() + 10, 90), (c.bottom(), c.bottom() - c.height() * .34, 165)):   # те же мягкие тени, что кладут сами приложения
        shade = QLinearGradient(0, top, 0, bottom)
        for at, part in ((0, 1.0), (.5, .42), (1, 0.0)):
            shade.setColorAt(at, QColor(0, 0, 0, round(strong * part)))
        p.fillRect(QRectF(c.left(), min(top, bottom), c.width(), abs(bottom - top)), shade)
    DRAW[app](_Screen(p, c))
    p.setBrush(Qt.NoBrush)                                         # граница безопасной зоны: тонкий пунктир, чтобы не спорил с кадром
    p.setPen(QPen(QColor(255, 255, 255, 120), 1, Qt.DashLine))
    p.drawRoundedRect(inner, 6, 6)
    p.restore()


class Apps(QWidget):
    """Три приложения в ряд, светлая плашка переезжает к выбранному."""
    picked = Signal(str)

    def __init__(self, now):
        super().__init__()
        self.now, self.hot, self.at = now, None, float([row[0] for row in APPS].index(now))
        self.setFixedHeight(38)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Приложение")

    def cell(self, n):
        w = (self.width() - 6) / len(APPS)
        return QRectF(3 + n * w, 3, w, self.height() - 6)

    def hit(self, at):
        return next((n for n in range(len(APPS)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        self.hot = self.hit(event.position())
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is None or event.button() != Qt.LeftButton or APPS[n][0] == self.now:
            return
        self.now = APPS[n][0]
        if reduced_motion():
            self.slide(n)
        else:
            animate(self, self.at, float(n), 220, self.slide)
        self.picked.emit(self.now)

    def slide(self, value):
        self.at = float(value)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        p.setBrush(blend(T["card"], T["fg"], .16))
        p.drawRoundedRect(self.cell(0).translated(self.at * self.cell(0).width(), 0), 6, 6)
        for n, (key, name, _) in enumerate(APPS):
            text(p, self.cell(n), name, 12.5, T["fg"] if key == self.now or n == self.hot else T["mu"], 600)


class Panel(QWidget):
    """Плашка над кнопкой: какое приложение и насколько заметно. Закрывается щелчком мимо."""
    EDGE, GAP = 14, 10          # поля вокруг плашки под тень; просвет до кнопки

    def __init__(self, parent, kept, size, changed, off):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.kept, self.changed, self.off = dict(kept), changed, off
        self.note = "" if upright(size) else "Ролик не вертикальный: показываю только поля по краям"
        with dark():
            self.apps = Apps(kept["app"])
            self.power = Fader("Заметность", 10, 100, kept["power"], lambda v: f"{v}%", lambda v: self.turn(power=v))
        self.apps.picked.connect(lambda app: self.turn(app=app))
        rows = QVBoxLayout(self)
        rows.setContentsMargins(self.EDGE + 16, self.EDGE + 46, self.EDGE + 16, self.EDGE + 14 + (22 if self.note else 0))
        rows.setSpacing(12)
        rows.addWidget(self.apps)
        rows.addWidget(self.power)
        self.setFixedWidth(380)
        self.setMouseTracking(True)
        self.hot = False

    def turn(self, **what):
        self.kept.update(what)
        self.changed(dict(self.kept))

    def shut_box(self):
        return QRectF(self.width() - self.EDGE - 16 - 82, self.EDGE + 11, 82, 28)

    def mouseMoveEvent(self, event):
        hot = self.shut_box().contains(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        if self.shut_box().contains(event.position()):
            self.off()
            return self.close()
        if not QRectF(self.rect()).adjusted(self.EDGE, self.EDGE, -self.EDGE, -self.EDGE).contains(event.position()):
            return self.close()

    def rise(self, over):
        """Встать над кнопкой (over — её верхняя середина на экране) и не вылезти за монитор."""
        self.adjustSize()
        room = (self.parentWidget().screen() if self.parentWidget() else self.screen()).availableGeometry()
        x = max(room.left(), min(over.x() - self.width() // 2, room.right() - self.width()))
        y = max(room.top(), over.y() - self.height() + self.EDGE - self.GAP)
        self.move(x, y)
        self.show()
        if not reduced_motion():
            self.setWindowOpacity(0.0)
            animate(self, 0.0, 1.0, 180, lambda v: (self.setWindowOpacity(float(v)), self.move(QPoint(x, y + round(8 * (1 - float(v)))))), QEasingCurve.OutCubic)

    def paintEvent(self, _):
        with dark():
            p = painter(self)
            card = QRectF(self.rect()).adjusted(self.EDGE, self.EDGE, -self.EDGE, -self.EDGE)
            p.setPen(Qt.NoPen)
            for n in range(self.EDGE):
                p.setBrush(QColor(0, 0, 0, 5))
                p.drawRoundedRect(card.adjusted(-n, -n + 3, n, n), 12 + n, 12 + n)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 12, 12)
            art.sign(p, "cut:phone", QRectF(card.left() + 16, card.top() + 16, 18, 18), T["fg"], 2)
            text(p, QRectF(card.left() + 42, card.top() + 11, 190, 28), "Как в приложении", 13.5, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            shut = self.shut_box()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line" if self.hot else "soft"]))
            p.drawRoundedRect(shut, 7, 7)
            art.sign(p, "cut:hidden", QRectF(shut.left() + 9, shut.center().y() - 7.5, 15, 15), T["fg"], 2)
            text(p, shut.adjusted(28, 0, -6, 0), "Скрыть", 12, T["fg"], 600)
            if self.note:
                size = 11.5
                while size > 9 and QFontMetricsF(face(size, 500)).horizontalAdvance(self.note) > card.width() - 32:
                    size -= .5
                text(p, QRectF(card.left() + 16, card.bottom() - 32, card.width() - 32, 20), self.note, size, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)


strict(Apps)
