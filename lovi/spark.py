"""«Создай» — анонс будущего инструмента: перламутровая плитка на витрине и окошко «что будет»."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QWidget

from .llm.lens import matte
from .parts import font
from .toolparts import heading, painter
from .widgets import T, WINDOW, animate, button, window_shape

HUES = ("#ff5c39", "#ffb02e", "#3ddc97", "#35a7ff", "#a45cff", "#ff5cae")
NAME, NOTE = "Создай", "Свой инструмент через AI"
POINTS = (
    ("Опиши словами, что нужно", "«Переименуй фото по дате и сожми до 500 КБ»"),
    ("Инструмент соберёт локальная модель", "Из LOVI AI: всё на твоём компьютере"),
    ("В стиле LOVI с первого раза", "Наши кнопки, анимации и значки уже внутри"),
    ("Поправь тоже словами", "«Добавь выбор папки», «сделай кнопку крупнее»"),
    ("Проверь на своих файлах", "Сначала пробный прогон, оригиналы не трогаются"),
    ("Инструмент твой", "Своё имя, значок и место на витрине"),
)


def star(middle, r):
    """Четырёхлучевая искра с тонкими лучами."""
    path = QPainterPath(middle + QPointF(0, -r))
    for ax, ay, bx, by in ((0, -1, 1, 0), (1, 0, 0, 1), (0, 1, -1, 0), (-1, 0, 0, -1)):
        first = QPointF(ax * .39 + bx * .08, ay * .39 + by * .08) * r
        second = QPointF(ax * .08 + bx * .39, ay * .08 + by * .39) * r
        path.cubicTo(middle + first, middle + second, middle + QPointF(bx, by) * r)
    return path


def pearl(p, box, radius):
    """Перламутр: карточка, три мягких отлива у правого верхнего угла и матовое зерно."""
    shape = QPainterPath()
    shape.addRoundedRect(box, radius, radius)
    p.fillPath(shape, QColor(T["card"]))
    for x, y, reach, hue, alpha in ((1.0, 0.0, .9, "#9b6bff", 52), (1.0, .55, .7, "#35a7ff", 38),
                                    (.7, 0.0, .65, "#ff5fa2", 42)):
        middle = QPointF(box.left() + box.width() * x, box.top() + box.height() * y)
        shine = QRadialGradient(middle, max(box.width(), box.height()) * reach)
        color = QColor(hue)
        color.setAlpha(alpha)
        shine.setColorAt(0, color)
        color.setAlpha(0)
        shine.setColorAt(1, color)
        p.fillPath(shape, shine)
    matte(p, box, radius)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T["line"]), 1))
    p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), radius, radius)


def contour(p, middle, r, turn, strength=1.0):
    """Крупная искра из трёх вложенных радужных контуров."""
    p.save()
    p.translate(middle)
    p.rotate(turn)
    colors = QLinearGradient(-r, r, r, -r)
    for i, hue in enumerate(HUES):
        colors.setColorAt(i / (len(HUES) - 1), QColor(hue))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(colors, 1.25))
    for size, alpha in ((1.0, 1.0), (.71, .6), (.43, .35)):
        p.setOpacity(alpha * strength)
        p.drawPath(star(QPointF(), r * size))
    p.restore()


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def line_spark(p, middle, r, t, strength=1.0):
    """«Линия»: искра рисуется тонкой линией (контур, внутренний контур, ядро),
    держится и стирается с другого конца; рядом лениво плавают три точки."""
    cycle = 7.0
    colors = QLinearGradient(middle.x() - r, middle.y() + r, middle.x() + r, middle.y() - r)
    for i, hue in enumerate(("#ffb199", "#b79bff", "#6fd6e8")):
        colors.setColorAt(i / 2, QColor(hue))
    p.save()
    p.setBrush(Qt.NoBrush)
    width = 1.4
    for n, size in enumerate((1.0, .62, .3)):
        phase = ((t % cycle) / cycle - n * .05) % 1.0
        grow = _ease(phase / .5)                     # рисуется
        erase = _ease((phase - .78) / .22)           # стирается с начала
        path = star(middle, r * size)
        whole = path.length()
        head, tail = grow * whole, erase * whole
        if head - tail < 1:
            continue
        pen = QPen(colors, width, Qt.CustomDashLine, Qt.RoundCap, Qt.RoundJoin)
        pen.setDashPattern([(head - tail) / width, (whole + 40) / width])
        pen.setDashOffset(-tail / width)
        p.setPen(pen)
        p.setOpacity(strength * min(1.0, (head - tail) / 30))
        p.drawPath(path)
    p.setPen(Qt.NoPen)
    for n, (dx, dy, shade) in enumerate(((.86, -.74, "#b79bff"), (-.78, .82, "#ffb199"), (.82, .8, "#6fd6e8"))):
        wave = .5 + .5 * __import__("math").sin(t * .9 + n * 2.1)
        colour = QColor(shade)
        p.setOpacity(strength * (.2 + .7 * wave))
        p.setBrush(colour)
        p.drawEllipse(middle + QPointF(dx * r - 6 * wave, dy * r - 10 * wave), 2.4, 2.4)
    pulse = .5 + .5 * __import__("math").sin(t * 1.8)
    p.setOpacity(strength * (.95 - .45 * pulse))
    p.setBrush(colors)
    p.drawEllipse(middle, 2.6 + 2.4 * pulse, 2.6 + 2.4 * pulse)
    p.restore()


def caps(p, rect):
    face = font(9)
    face.setLetterSpacing(face.SpacingType.AbsoluteSpacing, 2.4)
    p.setFont(face)
    p.setPen(QColor(T["mu"]))
    p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, "СКОРО")


class Ticking:
    """Кадры идут, только пока виджет видно."""

    def start_clock(self):
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.advance)

    def now(self):
        return time.monotonic() - self.born

    def showEvent(self, _):
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()


class SparkCard(QAbstractButton):
    key, name, note = "spark", NAME, NOTE

    def __init__(self, parent):
        super().__init__(parent)
        self.lift, self.anim = 0.0, None
        self.home = None
        self.born = time.monotonic()
        self.phase, self.last = 0.0, time.monotonic()   # время искры копится, без прыжков при наведении
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{NAME}. {NOTE}. Скоро. Нажми, чтобы узнать, что будет")
        self.setAttribute(Qt.WA_Hover)

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def go(self, goal):
        if self.anim:
            self.anim.stop()
        self.anim = animate(self, float(self.lift), goal, 800, self._set, QEasingCurve.OutCubic)
        self.anim.destroyed.connect(self._forget)

    def _forget(self, *_):
        self.anim = None

    def _set(self, value):
        self.lift = value
        self.update()

    def enterEvent(self, _):
        self.go(1.0)

    def leaveEvent(self, _):
        self.go(0.0)

    def paintEvent(self, _):
        p = painter(self)
        k = self.lift
        stamp = time.monotonic()
        self.phase += min(stamp - self.last, .1) * (1 + .8 * k)
        self.last = stamp
        box = QRectF(self.rect()).adjusted(3, 7, -3, -3).translated(0, -4 * k)
        pearl(p, box, 24)
        small = self.height() < 114
        clip = QPainterPath()
        clip.addRoundedRect(box, 24, 24)
        p.save()
        p.setClipPath(clip)
        r = box.height() * .53
        line_spark(p, QPointF(box.right() - r * .36, box.top() + r * .26), r * (1 + .06 * k),
                   self.phase)
        p.restore()
        left = box.left() + min(22.0, box.width() * .11)
        wide = box.right() - left - 8
        if not small:
            caps(p, QRectF(left, box.top() + 14, wide, 18))
        low = box.bottom() - (14 if small else 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(14 if small else 20))
        name_at = low - (26 if small else 52)
        p.drawText(QRectF(left, name_at, wide, 28 if small else 32),
                   Qt.AlignLeft | Qt.AlignBottom, NAME)
        if not small:
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(left, low - 17, wide, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(NOTE, Qt.ElideRight, int(wide)))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 26, 26)


class SparkWindow(Ticking, QWidget):
    """Окошко поверх программы: по пунктам, что будет в инструменте."""
    WIDE, HIGH, HEAD = 520, 540, 158

    def __init__(self, host):
        super().__init__(host)
        self.t, self.anim = 0.0, None
        self.chosen, self.opened = 0, [1.0] + [0.0] * (len(POINTS) - 1)
        self.start_clock()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{NAME}: что будет. " + ". ".join(a for a, _ in POINTS))
        self.close_btn = button("Жду с нетерпением", "go", self.leave)
        self.close_btn.setParent(self)
        self.hide()

    def open(self, area):
        self.setGeometry(area)
        self.chosen, self.opened = 0, [1.0] + [0.0] * (len(POINTS) - 1)
        self.close_btn.setStyleSheet(
            f"QPushButton {{ background: {T['fg']}; color: {T['card']}; border: none;"
            " border-radius: 22px; padding: 0 26px; min-height: 44px; font-weight: 700; }")
        self.show()
        self.raise_()
        self.setFocus()
        self.born = time.monotonic()
        self.run(1.0, 460, QEasingCurve.OutBack)

    def leave(self):
        self.run(0.0, 220, QEasingCurve.InCubic)

    def run(self, goal, length, curve):
        if self.anim:
            self.anim.stop()
        self.anim = animate(self, float(self.t), goal, length, self.step, curve)
        self.anim.destroyed.connect(self._forget)

    def _forget(self, *_):
        self.anim = None

    def step(self, value):
        self.t = value
        self.close_btn.move(self.button_place())
        if value <= .001:
            self.hide()
        self.update()

    def card(self):
        scale = min(1.0, (self.height() - 24) / self.HIGH)
        high = self.HIGH * scale
        return QRectF((self.width() - self.WIDE) / 2,
                      (self.height() - high) / 2 + 34 * (1 - self.t), self.WIDE, high)

    def button_place(self):
        card = self.card()
        self.close_btn.adjustSize()
        return QPointF(card.right() - self.close_btn.width() - 24,
                       card.bottom() - self.close_btn.height() - 18).toPoint()

    def rows(self):
        """Строки списка: раскрытая выше остальных."""
        card = self.card()
        k = card.height() / self.HIGH
        top, out = card.top() + self.HEAD * k, []
        for share in self.opened:
            high = (43 + 22 * share) * k
            out.append(QRectF(card.left() + 32, top, card.width() - 64, high))
            top += high
        return out

    def choose(self, index):
        self.chosen = index % len(POINTS)
        self.update()

    def under(self, point):
        return next((i for i, row in enumerate(self.rows()) if row.contains(point)), None)

    def mouseMoveEvent(self, event):
        index = self.under(event.position())
        self.setCursor(Qt.PointingHandCursor if index is not None
                       or self.cross().contains(event.position()) else Qt.ArrowCursor)
        if index is not None:
            self.choose(index)

    def mousePressEvent(self, event):
        index = self.under(event.position())
        if index is not None:
            return self.choose(index)
        if not self.card().contains(event.position()) or self.cross().contains(event.position()):
            self.leave()

    def advance(self):
        self.opened = [v + ((i == self.chosen) - v) * .28 for i, v in enumerate(self.opened)]
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.leave()
        if event.key() in (Qt.Key_Down, Qt.Key_Up):
            return self.choose(self.chosen + (1 if event.key() == Qt.Key_Down else -1))
        super().keyPressEvent(event)

    def cross(self):
        card = self.card()
        return QRectF(card.right() - 48, card.top() + 14, 34, 34)

    def paintEvent(self, _):
        p = painter(self)
        now, shown = self.now(), min(1.0, max(0.0, self.t))
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        p.setOpacity(shown)
        p.fillPath(window_shape(self.rect(), radius), QColor(20, 18, 15, 135))
        card = self.card()
        pearl(p, card, 30)
        shape = QPainterPath()
        shape.addRoundedRect(card, 30, 30)
        p.save()
        p.setClipPath(shape)
        contour(p, QPointF(card.right() + 4, card.top() - 6), 170, 6 * min(1.0, now / 1.2), .85 * shown)
        p.restore()
        p.setOpacity(shown)
        k = card.height() / self.HIGH
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(36))
        p.drawText(QRectF(card.left() + 32, card.top() + 38 * k, 360, 48),
                   Qt.AlignLeft | Qt.AlignVCenter, NAME)
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.left() + 32, card.top() + 96 * k, card.width() - 64, 22),
                   Qt.AlignLeft | Qt.AlignVCenter, "Создай свой инструмент через AI. Скоро.")
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawEllipse(self.cross())
        p.setFont(font(13, False))
        p.setPen(QColor(T["fg"]))
        p.drawText(self.cross(), Qt.AlignCenter, "✕")
        for i, ((title, note), row, share) in enumerate(zip(POINTS, self.rows(), self.opened)):
            come = min(1.0, max(0.0, (now - .12 - i * .07) / .4))
            come = 1 - (1 - come) ** 3
            p.setOpacity(shown * come)
            area = row.translated(0, 10 * (1 - come))
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawLine(area.topLeft(), area.topRight())
            line = QRectF(area.left(), area.top() + 11 * k, area.width(), 21)
            p.setFont(heading(11))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(line.left(), line.top(), 36, 21), Qt.AlignLeft | Qt.AlignVCenter,
                       f"0{i + 1}")
            p.setFont(font(14))
            p.setPen(QColor(T["fg"]))
            p.drawText(line.adjusted(40, 0, -24, 0), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.save()                      # плюс поворачивается в крестик
            p.translate(line.right() - 6, line.center().y())
            p.rotate(45 * share)
            p.setPen(QPen(QColor(T["mu"]), 1.4))
            p.drawLine(QPointF(-4.5, 0), QPointF(4.5, 0))
            p.drawLine(QPointF(0, -4.5), QPointF(0, 4.5))
            p.restore()
            if share > .02:
                p.setOpacity(shown * come * share)
                p.setFont(font(12, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(line.left() + 40, line.bottom() + 1, line.width() - 40, 19),
                           Qt.AlignLeft | Qt.AlignVCenter, note)
        p.setOpacity(shown)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.left() + 32, card.bottom() - 62, 220, 40),
                   Qt.AlignLeft | Qt.AlignVCenter, "Инструмент в разработке.\nСписок может меняться.")
        self.close_btn.move(self.button_place())
