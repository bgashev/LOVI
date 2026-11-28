"""«Комета»: пока файл качается, свет бежит по кромке кнопки, в колбах пузыри,
по крупному весу идёт блик. Видно, что программа не зависла."""
import math
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget

from .widgets import T

WAIT = ("Стучусь на сервер", "Выбираю дорожки", "Жду первые байты", "Площадка думает")
MERGE = ("Склеиваю видео и звук", "Навожу порядок", "Почти готово")
MERGING = ("Обрабатываю", "Вшиваю субтитры")
TURN = 2.2  # секунд на одну фразу


def noise(seed):
    x = math.sin(seed * 127.1 + 3.7) * 43758.5
    return x - math.floor(x)


def phase_of(progress, stage):
    """wait — процентов ещё нет, load — идут, merge — склейка после загрузки."""
    if stage in MERGING:
        return "merge"
    return "load" if progress else "wait"


def status(phase, since, progress, stage="", detail=""):
    if phase == "load":
        return f"Качаю · {progress * 100:.0f}%"
    if phase == "merge":
        words = ("Вшиваю субтитры",) + MERGE[1:] if stage == "Вшиваю субтитры" else MERGE
    elif stage == "Качаю фото":  # у фото процентов нет, зато есть счётчик
        return " · ".join(x for x in (stage, detail) if x)
    else:
        words = WAIT
    return words[int(since / TURN) % len(words)]


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def edge(rect, distance):
    """Точка на кромке «таблетки» через distance пикселей от середины верха."""
    radius = rect.height() / 2
    straight = max(rect.width() - rect.height(), 0.0)
    arc = math.pi * radius
    s = distance % (2 * straight + 2 * arc)
    left, right, middle = rect.left() + radius, rect.right() - radius, rect.center().y()
    if s < straight / 2:
        return QPointF(rect.center().x() + s, rect.top())
    s -= straight / 2
    if s < arc:
        a = -math.pi / 2 + s / radius
        return QPointF(right + math.cos(a) * radius, middle + math.sin(a) * radius)
    s -= arc
    if s < straight:
        return QPointF(right - s, rect.bottom())
    s -= straight
    if s < arc:
        a = math.pi / 2 + s / radius
        return QPointF(left + math.cos(a) * radius, middle + math.sin(a) * radius)
    return QPointF(left + s - arc, rect.top())


def perimeter(rect):
    return 2 * max(rect.width() - rect.height(), 0.0) + math.pi * rect.height()


def _color(alpha):
    color = QColor(T["ac"])
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def _dot(p, point, radius, color):
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(point, radius, radius)


def _trail(p, rect, head, length, width, parts=40):
    before = edge(rect, head)
    for i in range(1, parts + 1):
        k = i / parts
        after = edge(rect, head - length * k)
        strength = (1 - k) ** 1.5
        for extra, alpha in ((6.0, .16), (0.0, 1.0)):  # ореол и сама нить
            p.setPen(QPen(_color(strength * alpha), width * (1 - k * .75) + extra * (1 - k),
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(before, after)
        before = after


def _head(p, point):
    glow = QRadialGradient(point, 11)
    glow.setColorAt(0, _color(.7))
    glow.setColorAt(1, _color(0))
    _dot(p, point, 11, glow)
    _dot(p, point, 4, _color(1))
    _dot(p, point, 1.7, QColor("#FFFFFF"))


def paint(p, rect, t, phase, progress):
    """Свет на кнопке. rect — сама кнопка, обрезка по её форме уже стоит."""
    inner = rect.adjusted(4, 4, -4, -4)
    around = perimeter(inner)
    if phase == "load":
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width() * progress, rect.height()),
                   _color(.22))
        head = around * progress
        _trail(p, inner, head, head, 3.2, 60)
        _head(p, edge(inner, head))
        return
    comets = 3 if phase == "merge" else 2
    run = t * (330 if phase == "merge" else 240) + math.sin(t * 2.4) * 55
    spot = QPointF(edge(inner, run).x(), rect.center().y())
    wash = QRadialGradient(spot, 130)
    wash.setColorAt(0, _color(.2))
    wash.setColorAt(1, _color(0))
    p.fillRect(rect, wash)
    for j in range(comets):
        head = run + j * around / comets
        _trail(p, inner, head, around * (.2 if phase == "merge" else .32), 3.4)
        _head(p, edge(inner, head))
        for i in range(8):
            k = (t * 2 + noise(i + j)) % 1
            point = edge(inner, head - k * 110)
            point += QPointF((noise(i) - .5) * 18 * k, (noise(i + .5) - .5) * 18 * k)
            _dot(p, point, 1.8 * (1 - k), _color(1 - k))


def bubbles(p, tube, t):
    """Пузыри в колбе, пока идёт работа."""
    low, high = tube.bottom() - 14, tube.top() + 22
    for i in range(10):
        seed = i + tube.width()
        k = (t * (.22 + noise(seed) * .3) + noise(i + .6)) % 1
        x = (tube.left() + 12 + noise(seed + .2) * (tube.width() - 24)
             + math.sin(t * 2 + i) * 3)
        color = QColor("#FFFFFF")
        color.setAlphaF(.55 * math.sin(k * math.pi))
        _dot(p, QPointF(x, low - k * (low - high)), 1.5 + noise(i + .8) * 3.0, color)


class Shine(QWidget):
    """Блик, который проходит по цифрам крупного веса."""

    def __init__(self, label):
        super().__init__(label)
        self.label, self.on = label, False
        self.picture = QPixmap()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.step)
        label.installEventFilter(self)
        self.hide()

    def set_on(self, on):
        if on == self.on:
            return
        self.on = on
        if on:
            self.setGeometry(self.label.rect())
            self.timer.start()
            self.step()
            self.show()
        else:
            self.timer.stop()
            self.hide()

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(self.label.rect())
        return False

    def step(self):
        if not self.label.isVisible():
            return
        ratio = self.label.devicePixelRatioF()
        picture = QPixmap(self.label.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.transparent)
        self.hide()  # блик не должен попасть в собственный снимок
        self.label.render(picture, QPoint(), QRegion(), QWidget.RenderFlags(0))
        width = self.width()
        x = width / 2 - 110 + (time.monotonic() * 130) % 240
        light = QLinearGradient(x - 28, 0, x + 28, 0)
        for at, alpha in ((0, 0), (.5, 1), (1, 0)):
            light.setColorAt(at, _color(alpha))
        p = QPainter(picture)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(self.label.rect(), light)
        p.end()
        self.picture = picture
        self.show()
        self.update()

    def paintEvent(self, _):
        QPainter(self).drawPixmap(0, 0, self.picture)
