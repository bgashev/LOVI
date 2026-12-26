"""Одна всплывающая капсула вместо рядов кнопок: просмотр фото и плеер.

Двинул мышью — капсула выплыла, замер — ушла вместе с названием и курсором. Всё, что на ней
лежит, рисуется с её прозрачностью (alpha), поэтому появление и уход плавные."""
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from .. import pace
from ..editor.controls import draw_icon
from ..studio import face
from ..toolparts import painter
from ..widgets import T, reduced_motion

AWAKE = 1.7        # секунд покоя до ухода
FADE = .26         # секунд на появление и уход
HIGH = 56          # высота самой капсулы
HUD = 52           # место над ней под короткую надпись
MARGIN = 10        # поля под тень
NIGHT = "#0B0A09"   # подложка в тёмной теме: почти чёрная, поверх кино серая бросалась в глаза
SPACE, AIR = 3, 7   # просвет между кнопками и вокруг волны


def ease(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def shade(name, share):
    colour = QColor(T.get(name, name))
    colour.setAlphaF(colour.alphaF() * max(0.0, min(1.0, share)))
    return colour


def plate(p, rect, alpha, radius=None):
    """Стекло капсулы: плотная матовая подложка, мягкая тень и тонкий светлый край."""
    radius = rect.height() / 2 if radius is None else radius
    p.setPen(Qt.NoPen)
    for grow, dark in ((7, 7), (4, 11), (2, 16)):
        p.setBrush(QColor(0, 0, 0, round(dark * alpha)))
        p.drawRoundedRect(rect.adjusted(-grow, -grow + 3, grow, grow + 3), radius + grow, radius + grow)
    p.setBrush(shade(NIGHT if QColor(T["bg"]).lightness() < 90 else "card", .94 * alpha))
    p.drawRoundedRect(rect, radius, radius)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(shade("fg", .10 * alpha), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)


class Dot(QAbstractButton):
    """Круглая кнопка капсулы. go — главная, цветная."""

    def __init__(self, icon, title, keys="", slot=None, go=False, wide=False):
        super().__init__()
        self.icon_name, self.go, self.wide = icon, go, wide   # wide: прячется, когда места мало
        self.setToolTip(f"{title} · {keys}" if keys else title)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)     # иначе пробел «нажимает» кнопку вместо паузы
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(*((46, 46) if go else (40, 40)))
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def set_icon(self, name):
        if name != self.icon_name:
            self.icon_name = name
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        alpha = getattr(self.parentWidget(), "alpha", 1.0)
        c, r = QPointF(self.width() / 2, self.height() / 2), self.width() / 2
        r *= .9 if self.isDown() else 1
        on = self.isCheckable() and self.isChecked()
        p.setPen(Qt.NoPen)
        if self.go or on:
            p.setBrush(shade("ac2" if self.underMouse() else "ac", alpha))
            p.drawEllipse(c, r, r)
        elif self.underMouse():
            p.setBrush(shade("fg", .10 * alpha))
            p.drawEllipse(c, r, r)
        p.setOpacity(alpha)
        if self.go and self.icon_name in ("play", "pause"):     # главный знак сплошной
            p.setPen(QPen(QColor(T["on"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(QColor(T["on"]))
            if self.icon_name == "play":
                p.drawPolygon([c + QPointF(-4.5, -7), c + QPointF(8, 0), c + QPointF(-4.5, 7)])
            else:
                p.drawRoundedRect(QRectF(c.x() - 6.5, c.y() - 7, 3.5, 14), 1, 1)
                p.drawRoundedRect(QRectF(c.x() + 3, c.y() - 7, 3.5, 14), 1, 1)
            return
        side = 19
        draw_icon(p, self.icon_name, QRectF(c.x() - side / 2, c.y() - side / 2, side, side),
                  T["on"] if self.go or on else T["fg"])


class Word(QAbstractButton):
    """Кнопка со словом: «В LOVI»."""

    def __init__(self, text, title, slot):
        super().__init__()
        self.setText(text)
        self.setToolTip(title)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.wide = False
        self.setFixedSize(round(QFontMetricsF(face(12, 700)).horizontalAdvance(text)) + 26, 40)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = painter(self)
        alpha = getattr(self.parentWidget(), "alpha", 1.0)
        p.setPen(Qt.NoPen)
        p.setBrush(shade("ac", (.30 if self.underMouse() else .17) * alpha))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 3, 0, -3), 17, 17)
        p.setFont(face(12, 700))
        p.setPen(shade("fg", alpha))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class Clock(QWidget):
    """Время: «1:02 / 3:40»."""
    wide = False

    def __init__(self):
        super().__init__()
        self.words = ""
        self.setFixedSize(96, 40)

    def say(self, words):
        if words != self.words:
            self.words = words
            need = round(QFontMetricsF(face(12, 600)).horizontalAdvance(words)) + 14
            if need > self.width():      # часы у длинного фильма: капсула подрастает, но не дрожит
                self.setFixedWidth(need)
                self.parentWidget().place()
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(face(12, 600))
        p.setPen(shade("mu", getattr(self.parentWidget(), "alpha", 1.0)))
        p.drawText(self.rect(), Qt.AlignCenter, self.words)


class Wave(QWidget):
    """Перемотка: волна файла, а пока она не посчитана — ровная линия."""
    seek = Signal(float)
    hovered = Signal(float)     # доля под мышью; -1 — ушла
    wide = False

    def __init__(self):
        super().__init__()
        self.ticks, self.band = [], None        # главы и отметки, повторяемый отрезок: доли файла
        self.share, self.length, self.peaks, self.at = 0.0, 0.0, [], None
        self.setFixedHeight(44)
        self.setMinimumWidth(120)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Перемотка")

    def take(self, x):
        self.share = max(0.0, min(1.0, x / max(1, self.width())))
        self.seek.emit(self.share)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.take(event.position().x())

    def mouseMoveEvent(self, event):
        self.at = event.position().x()
        if event.buttons() & Qt.LeftButton:
            self.take(self.at)
        self.hovered.emit(max(0.0, min(1.0, self.at / max(1, self.width()))))
        self.update()

    def hideEvent(self, _):
        self.hovered.emit(-1.0)

    def leaveEvent(self, _):
        self.at = None
        self.hovered.emit(-1.0)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        alpha = getattr(self.parentWidget(), "alpha", 1.0)
        w, middle, step = self.width(), self.height() / 2, 5
        count = max(1, w // step)
        done, rest = shade("ac", alpha), shade("fg", .26 * alpha)
        p.setPen(Qt.NoPen)
        if self.band:
            a, b = self.band[0] * w, (self.share if self.band[1] is None else self.band[1]) * w
            p.setBrush(shade("ac", .16 * alpha))
            p.drawRoundedRect(QRectF(min(a, b) - 3, 1, max(6.0, abs(b - a) + 6), self.height() - 2), 9, 9)
        p.setBrush(shade("fg", .62 * alpha))
        for spot in self.ticks:         # точка над волной: здесь глава или отметка
            p.drawEllipse(QPointF(min(w - 2.0, max(2.0, spot * w)), 2.4), 2.0, 2.0)
        for i in range(count):
            high = 4.0
            if self.peaks:
                high = max(3.0, self.peaks[i * len(self.peaks) // count] * (self.height() - 12))
            if self.at is not None:      # у курсора волна чуть приподнимается
                high += 6 * max(0.0, 1 - abs(i * step - self.at) / 34)
            p.setBrush(done if (i + .5) / count <= self.share else rest)
            p.drawRoundedRect(QRectF(i * step, middle - high / 2, 3, high), 1.5, 1.5)


class Line(QWidget):
    """Гладкая полоска громкости."""
    valueChanged = Signal(int)
    wide = True

    def __init__(self, name):
        super().__init__()
        self.share = 0.0
        self.setFixedSize(74, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)

    def value(self):
        return round(self.share * 100)

    def setValue(self, value):
        value = max(0, min(100, int(value)))
        if value != self.value():
            self.share = value / 100
            self.update()
            self.valueChanged.emit(value)

    def take(self, x):
        self.setValue(round((x - 6) / max(1, self.width() - 12) * 100))

    def mousePressEvent(self, event):
        self.take(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.take(event.position().x())

    def paintEvent(self, _):
        p = painter(self)
        alpha = getattr(self.parentWidget(), "alpha", 1.0)
        middle, wide = self.height() / 2, self.width() - 12
        p.setPen(Qt.NoPen)
        p.setBrush(shade("fg", .2 * alpha))
        p.drawRoundedRect(QRectF(6, middle - 2, wide, 4), 2, 2)
        p.setBrush(shade("fg", alpha))
        p.drawRoundedRect(QRectF(6, middle - 2, max(4.0, wide * self.share), 4), 2, 2)
        p.drawEllipse(QPointF(6 + wide * self.share, middle), 6, 6)


class Gap(QWidget):
    wide = True

    def __init__(self):
        super().__init__()
        self.setFixedSize(11, 40)

    def paintEvent(self, _):
        painter(self).fillRect(QRectF(5, 9, 1, 22), shade("fg", .14 * getattr(self.parentWidget(), "alpha", 1.0)))


class Capsule(QWidget):
    """Сама капсула и короткая надпись над ней. over=True — отдельное прозрачное окошко:
    над видео обычный виджет не виден, видео рисует система."""

    def __init__(self, host, over=False):
        super().__init__(host)
        self.host, self.over = host, over
        self.items, self.stretch = [], None
        self.alpha, self.hud, self.hud_alpha, self.words = 1.0, "", 0.0, 0.0
        self.area = QRect()
        if over:
            self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint
                                | Qt.WindowDoesNotAcceptFocus)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
            host.window().installEventFilter(self)
        self.wanted = not over      # должна ли быть на экране (у отдельного окошка решает плеер)
        self.fading = QTimer(self)
        pace.tune(self.fading)
        self.fading.timeout.connect(self.hud_step)

    def eventFilter(self, _, event):
        if event.type() in (QEvent.Move, QEvent.Resize):
            self.place()
        elif event.type() in (QEvent.Show, QEvent.Hide, QEvent.WindowStateChange):
            self.present()
        return False

    def want(self, on):
        self.wanted = on
        self.present()

    def present(self):
        """Показать или спрятать: невидимая капсула мышь не ловит."""
        window = self.host.window()
        on = self.wanted and (self.alpha > .01 or self.hud_alpha > .01) and (
            not self.over or (window.isVisible() and not window.isMinimized()))
        if on == self.isHidden():
            self.setVisible(on)
            if on:
                self.place()
                self.raise_()

    def add(self, *items):
        for item in items:
            item.setParent(self)
            self.items.append(item)
            item.show()
        return self

    def sizeHint(self):
        return QSize(self.need(False), HIGH + HUD + 2 * MARGIN)

    def need(self, tight):
        shown = [i for i in self.items if not (tight and i.wide)]
        return sum(max(i.minimumWidth(), 0) if i is self.stretch else i.width() for i in shown) \
            + SPACE * max(0, len(shown) - 1) + (2 * AIR if self.stretch else 0) + 12 + 2 * MARGIN

    def place(self, area=None):
        """Встать внизу по центру области area (в координатах хозяина)."""
        self.area = area = area or self.area
        if area.isEmpty():
            return
        room = area.width() - 16
        tight = self.need(False) > room
        wide = min(room, self.need(tight) + (240 if self.stretch else 0))
        high = HIGH + HUD + 2 * MARGIN
        drop = round((1 - ease(self.alpha)) * 22)
        spot = QPoint(area.x() + (area.width() - wide) // 2, area.bottom() - high - 4 + drop)
        if self.over:
            spot = self.host.mapToGlobal(spot)
        self.setGeometry(QRect(spot, QSize(wide, high)))
        shown = [i for i in self.items if not (tight and i.wide)]
        spare = wide - self.need(tight)
        x = MARGIN + 6
        for item in self.items:
            item.setVisible(item in shown)
            if item not in shown:
                continue
            if item is self.stretch:
                item.resize(item.minimumWidth() + spare, item.height())
                x += AIR
            item.move(x, HUD + MARGIN + (HIGH - item.height()) // 2)
            x += item.width() + SPACE + (AIR if item is self.stretch else 0)

    def fade(self, alpha):
        if alpha == self.alpha:
            return
        self.alpha = alpha
        for item in self.items:
            item.setEnabled(alpha > .5)
        self.present()
        self.place()
        self.repaint_all()

    def repaint_all(self):
        self.update()
        for item in self.items:
            item.update()

    def say(self, words):
        self.hud, self.words = words, time.monotonic()
        self.hud_alpha = 1.0
        self.fading.start()
        self.present()
        self.update()

    def hud_step(self):
        """Надпись держится около секунды и тает."""
        self.hud_alpha = max(0.0, min(1.0, 1 - (time.monotonic() - self.words - 1.3) / .4))
        if not self.hud_alpha:
            self.fading.stop()
            self.present()
        self.update()

    def holds(self, point):
        """Лежит ли мышь на самой капсуле: тогда она не уходит."""
        spot = self.mapFromGlobal(point)
        return self.isVisible() and self.alpha > .5 and \
            self.rect().adjusted(0, HUD, 0, 0).contains(spot)

    def wheelEvent(self, event):
        event.ignore()
        if self.over:
            QApplication.sendEvent(self.host, event)

    def paintEvent(self, _):
        p = painter(self)
        if self.alpha > .01:
            plate(p, QRectF(MARGIN, HUD + MARGIN, self.width() - 2 * MARGIN, HIGH), self.alpha)
        if self.hud and self.hud_alpha > .01:
            p.setFont(face(13, 600))
            wide = min(self.width() - 2 * MARGIN, p.fontMetrics().horizontalAdvance(self.hud) + 32)
            box = QRectF((self.width() - wide) / 2, 6, wide, 32)
            plate(p, box, self.hud_alpha)
            p.setPen(shade("fg", self.hud_alpha))
            p.drawText(box.adjusted(12, 0, -12, 0), Qt.AlignCenter,
                       p.fontMetrics().elidedText(self.hud, Qt.ElideMiddle, round(wide) - 24))


class Title(QWidget):
    """Название файла и сведения: стеклянная плашка поверх картинки, уходит вместе с капсулой."""

    def __init__(self, parent):
        super().__init__(parent)
        self.name, self.note, self.alpha = "", "", 1.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def show_text(self, name, note=""):
        if (name, note) != (self.name, self.note):
            self.name, self.note = name, note
            self.fit()

    def fit(self):
        a = QFontMetricsF(face(13, 700)).horizontalAdvance(self.name)
        b = QFontMetricsF(face(12, 500)).horizontalAdvance(self.note)
        room = max(80, self.parentWidget().width() - 190)
        self.setGeometry(6, 2, round(min(room, a + b + (14 if b else 0) + 2 * MARGIN + 34)), 34 + 2 * MARGIN)
        self.update()

    def paintEvent(self, _):
        if not self.name or self.alpha < .01:
            return
        p = painter(self)
        box = QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        plate(p, box, self.alpha)
        p.setFont(face(12, 500))
        side = min(max(0, box.width() - 90), p.fontMetrics().horizontalAdvance(self.note) + 2) if self.note else 0
        p.setPen(shade("mu", self.alpha))
        p.drawText(box.adjusted(0, 0, -15, 0), Qt.AlignRight | Qt.AlignVCenter, self.note)
        p.setFont(face(13, 700))
        p.setPen(shade("fg", self.alpha))
        wide = box.width() - 30 - (side + 12 if side else 0)
        p.drawText(QRectF(box.x() + 15, box.y(), wide, box.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideMiddle, max(10, round(wide))))


class Quiet(QObject):
    """Следит за мышью и плавно прячет управление. stay() — причина не прятать (меню, панель)."""
    faded = Signal(float)

    def __init__(self, window, hold, stay=lambda: False):
        super().__init__(window)
        self.window, self.hold, self.stay = window, hold, stay
        self.alpha, self.goal, self.moved, self.pointer = 1.0, 1.0, time.monotonic(), QCursor.pos()
        self.watch = QTimer(self)
        self.watch.setInterval(90)
        self.watch.timeout.connect(self.look)
        self.motion = QTimer(self)
        self.motion.setTimerType(Qt.PreciseTimer)
        pace.tune(self.motion)
        self.motion.timeout.connect(self.step)
        self.stamp = 0.0
        window.installEventFilter(self)

    def eventFilter(self, _, event):
        kind = event.type()
        if kind == QEvent.Show:
            self.wake()
            self.watch.start()
        elif kind == QEvent.Hide:
            self.watch.stop()
        return False

    def wake(self):
        self.moved = time.monotonic()
        self.aim(1.0)

    def look(self):
        point = QCursor.pos()
        inside = self.window.rect().contains(self.window.mapFromGlobal(point))
        if point != self.pointer:
            self.pointer = point
            if inside:
                return self.wake()
        if self.stay() or QApplication.activePopupWidget() or (inside and self.hold(point)) \
                or QApplication.mouseButtons() != Qt.NoButton:
            return self.wake() if self.goal else None
        if time.monotonic() - self.moved > AWAKE:
            self.aim(0.0)

    def aim(self, goal):
        if goal != self.goal:
            self.goal = goal
            if reduced_motion():
                self.alpha = goal
                return self.faded.emit(goal)
            self.stamp = time.monotonic()
            self.motion.start()

    def step(self):
        now = time.monotonic()
        part, self.stamp = (now - self.stamp) / FADE, now
        self.alpha = min(self.goal, self.alpha + part) if self.goal else max(0.0, self.alpha - part)
        if self.alpha == self.goal:
            self.motion.stop()
        self.faded.emit(self.alpha)

