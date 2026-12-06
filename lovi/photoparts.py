"""Детали «Фоторедактора»: «Капсула», фильтры, окно с фото, рамка кадра и меню «Дальше»."""
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QVBoxLayout, QWidget

from . import photo
from .parts import font
from .toolparts import heading, painter
from .widgets import T, animate, button

WIDE = 224
TINTS = {"sa": ("#8A8580", "#FF4D6D"), "te": ("#3D7BFF", "#FFA02E"), "ti": ("#3FBF6F", "#D65BD0")}


def pixmap(image):
    image = image.convert("RGBA")
    data = image.tobytes()
    return QPixmap.fromImage(QImage(data, image.width, image.height, image.width * 4,
                                    QImage.Format_RGBA8888).copy())


class Capsule(QWidget):
    """Вся плашка и есть ползунок: заливка растёт от нуля до значения."""
    changed = Signal(str, int)

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.key = key
        self.title, self.low, self.high, self.start = photo.CONTROLS[key]
        self.value, self.held = self.start, False
        self.setFixedSize(WIDE, 36)
        self.setCursor(Qt.SizeHorCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(self.title)

    def put(self, value):
        """Показать значение, никого не извещая."""
        self.value = value
        self.update()

    def set(self, value):
        value = int(min(max(round(value), self.low), self.high))
        if value != self.value:
            self.value = value
            self.update()
            self.changed.emit(self.key, value)

    def to(self, x):
        value = self.low + x / self.width() * (self.high - self.low)
        self.set(self.start if abs(value - self.start) < 4 else value)  # липнет к исходному

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.held = True
            self.to(event.position().x())

    def mouseMoveEvent(self, event):
        if self.held:
            self.to(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = False

    def mouseDoubleClickEvent(self, _):
        self.held = False
        self.set(self.start)

    def wheelEvent(self, event):
        event.ignore()  # колесо крутит колонку, а не значение

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        self.set(self.value + step)

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1 if self.isEnabled() else .4)
        body = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(body, 18, 18)
        p.fillPath(shape, QColor(T["soft"]))
        span = self.high - self.low
        at = body.width() * (self.value - self.low) / span
        zero = body.width() * max(-self.low, 0) / span
        colors = TINTS.get(self.key)
        tint = QColor(colors[self.value > 0] if colors else T["ac"])
        fade = QLinearGradient(zero, 0, at if at != zero else zero + 1, 0)
        near, far = QColor(tint), QColor(tint)
        near.setAlpha(55)
        far.setAlpha(165)
        fade.setColorAt(0, near)
        fade.setColorAt(1, far)
        p.save()
        p.setClipPath(shape)
        p.fillRect(QRectF(min(at, zero), 0, abs(at - zero), body.height()), fade)
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        x = min(max(at - 1.5, 8), body.width() - 11)
        p.drawRoundedRect(QRectF(x, 9, 3, body.height() - 18), 1.5, 1.5)
        p.setFont(font(11))
        p.setPen(QColor(T["fg"]))
        p.drawText(body.adjusted(16, 0, -16, 0), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        moved = self.value != self.start
        p.setPen(QColor(T["fg" if moved else "mu"]))
        shown = f"{self.value:+d}" if self.low < 0 and self.value else str(self.value)
        if self.key == "tilt":  # десятые доли градуса
            shown = (f"{self.value / 10:+.1f}°" if self.value else "0°").replace(".", ",")
        p.drawText(body.adjusted(16, 0, -16, 0), Qt.AlignRight | Qt.AlignVCenter, shown)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1))
            p.drawRoundedRect(body.adjusted(.5, .5, -.5, -.5), 18, 18)


class Section(QWidget):
    """Плашка раздела: заголовок с точкой, «сбросить» и его ползунки."""
    reset = Signal(tuple)

    def __init__(self, title, keys, extra=None, parent=None):
        super().__init__(parent)
        self.title = title
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 40, 10, 12)
        box.setSpacing(7)
        if extra:
            box.addWidget(extra, 0, Qt.AlignHCenter)
        self.capsules = [Capsule(key) for key in keys]
        for item in self.capsules:
            box.addWidget(item)
        self.wipe = button("сбросить", "", lambda: self.reset.emit(tuple(keys)))
        self.wipe.setParent(self)
        self.wipe.setFixedSize(86, 26)
        self.wipe.move(10 + WIDE - 86, 8)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        back = QColor(T["soft"])
        back.setAlphaF(.38)
        p.setBrush(back)
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(20, 22), 4, 4)
        p.setFont(heading(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(32, 11, 150, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)


class FilterTile(QAbstractButton):
    def __init__(self, index, parent=None):
        super().__init__(parent)
        self.index, self.name = index, photo.FILTERS[index][0]
        self.pix = QPixmap()
        self.setCheckable(True)
        self.setFixedSize(70, 74)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName("Фильтр " + self.name)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        area = QRectF(3, 6 if not self.underMouse() else 3, 64, 48)
        shape = QPainterPath()
        shape.addRoundedRect(area, 12, 12)
        p.save()
        p.setClipPath(shape)
        p.fillPath(shape, QColor(T["soft"]))
        if not self.pix.isNull():
            k = max(area.width() / self.pix.width(), area.height() / self.pix.height())
            w, h = area.width() / k, area.height() / k
            p.drawPixmap(area, self.pix, QRectF((self.pix.width() - w) / 2,
                                                (self.pix.height() - h) / 2, w, h))
        p.restore()
        if self.isChecked() or self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawPath(shape)
        p.setFont(font(10))
        p.setPen(QColor(T["fg" if self.isChecked() else "mu"]))
        p.drawText(QRectF(0, 56, 70, 16), Qt.AlignCenter, self.name)


class PhotoView(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.pix = QPixmap()
        self.setAccessibleName("Фото")

    def show_pix(self, pix):
        self.pix = pix
        self.update()

    def area(self):
        """Где на виджете лежит фото (пусто, пока фото нет)."""
        if self.pix.isNull():
            return QRectF()
        k = min(self.width() / self.pix.width(), self.height() / self.pix.height())
        w, h = self.pix.width() * k, self.pix.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def paintEvent(self, _):
        if self.pix.isNull():
            return
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        area = self.area()
        w, h = area.width(), area.height()
        shape = QPainterPath()
        shape.addRoundedRect(area, 18, 18)
        p.setClipPath(shape)
        if self.pix.hasAlphaChannel():  # под прозрачным фоном шахматка
            p.fillRect(area, QColor("#FFFFFF"))
            for row in range(int(h // 12) + 1):
                for column in range(row % 2, int(w // 12) + 1, 2):
                    p.fillRect(QRectF(area.left() + column * 12, area.top() + row * 12, 12, 12),
                               QColor("#D9D6D2"))
        p.drawPixmap(area, self.pix, QRectF(self.pix.rect()))


class CropBox(QWidget):
    """Рамка кадра поверх фото: тяни за углы и стороны, внутри — двигай."""
    changed = Signal(tuple)
    EDGE = 14      # насколько близко к краю считается «за край»
    SMALL = 40     # меньше рамку не сжать

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.box = photo.FULL
        self.ratio = None   # ширина к высоте, если пропорции заперты
        self.fine = False   # частая сетка, пока ровняют горизонт
        self.drag = None
        self.setMouseTracking(True)
        self.setAccessibleName("Рамка кадра")

    def area(self):
        pix = self.view.pix
        if pix.isNull():
            return QRectF()
        k = min(self.width() / pix.width(), self.height() / pix.height())
        w, h = pix.width() * k, pix.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def frame(self):
        a = self.area()
        x0, y0, x1, y1 = self.box
        return QRectF(a.x() + x0 * a.width(), a.y() + y0 * a.height(),
                      (x1 - x0) * a.width(), (y1 - y0) * a.height())

    def grip(self, point):
        """Что под мышью: пара (-1/0/1 по горизонтали и вертикали), "move" или None."""
        f, e = self.frame(), self.EDGE
        if not f.adjusted(-e, -e, e, e).contains(point):
            return None
        side = [-1 if abs(point.x() - f.left()) <= e else
                1 if abs(point.x() - f.right()) <= e else 0,
                -1 if abs(point.y() - f.top()) <= e else
                1 if abs(point.y() - f.bottom()) <= e else 0]
        if self.ratio and not all(side):  # с запертыми пропорциями тянут только за углы
            side = [0, 0]
        return tuple(side) if any(side) else "move"

    def mousePressEvent(self, event):
        grip = self.grip(event.position())
        if event.button() == Qt.LeftButton and grip:
            self.drag = (grip, event.position(), self.frame())

    def mouseReleaseEvent(self, _):
        self.drag = None
        self.update()

    def mouseMoveEvent(self, event):
        point = event.position()
        if not self.drag:
            grip = self.grip(point)
            if grip == "move":
                shape = Qt.SizeAllCursor
            elif not grip:
                shape = Qt.ArrowCursor
            elif not grip[1]:
                shape = Qt.SizeHorCursor
            elif not grip[0]:
                shape = Qt.SizeVerCursor
            else:
                shape = Qt.SizeFDiagCursor if grip[0] == grip[1] else Qt.SizeBDiagCursor
            return self.setCursor(shape)
        grip, start, was = self.drag
        self.put(self.dragged(grip, point - start, QRectF(was)))

    def dragged(self, grip, by, f):
        a, small = self.area(), self.SMALL
        if grip == "move":
            f.moveLeft(min(max(f.left() + by.x(), a.left()), a.right() - f.width()))
            f.moveTop(min(max(f.top() + by.y(), a.top()), a.bottom() - f.height()))
            return f
        sx, sy = grip
        if self.ratio:  # противоположный угол стоит на месте
            ax = f.right() if sx < 0 else f.left()
            ay = f.bottom() if sy < 0 else f.top()
            wide = max(f.width() + sx * by.x(), (f.height() + sy * by.y()) * self.ratio)
            room_x = ax - a.left() if sx < 0 else a.right() - ax
            room_y = ay - a.top() if sy < 0 else a.bottom() - ay
            low = small * max(self.ratio, 1)
            wide = min(max(wide, low), room_x, room_y * self.ratio)
            high = wide / self.ratio
            return QRectF(ax - wide if sx < 0 else ax, ay - high if sy < 0 else ay, wide, high)
        if sx < 0:
            f.setLeft(min(max(f.left() + by.x(), a.left()), f.right() - small))
        elif sx:
            f.setRight(max(min(f.right() + by.x(), a.right()), f.left() + small))
        if sy < 0:
            f.setTop(min(max(f.top() + by.y(), a.top()), f.bottom() - small))
        elif sy:
            f.setBottom(max(min(f.bottom() + by.y(), a.bottom()), f.top() + small))
        return f

    def put(self, f):
        a = self.area()
        clip = lambda v: round(min(max(v, 0.0), 1.0), 5)
        self.box = (clip((f.left() - a.left()) / a.width()), clip((f.top() - a.top()) / a.height()),
                    clip((f.right() - a.left()) / a.width()),
                    clip((f.bottom() - a.top()) / a.height()))
        self.update()
        self.changed.emit(self.box)

    def paintEvent(self, _):
        a = self.area()
        if a.isEmpty():
            return
        p = painter(self)
        f = self.frame()
        dim = QPainterPath()
        dim.addRect(a)
        hole = QPainterPath()
        hole.addRect(f)
        p.fillPath(dim.subtracted(hole), QColor(0, 0, 0, 150))
        parts = 9 if self.fine or (self.drag and self.drag[0] != "move") else 3
        p.setPen(QPen(QColor(255, 255, 255, 70 if parts == 9 else 110), 1))
        for i in range(1, parts):
            x, y = f.left() + f.width() * i / parts, f.top() + f.height() * i / parts
            p.drawLine(QPointF(x, f.top()), QPointF(x, f.bottom()))
            p.drawLine(QPointF(f.left(), y), QPointF(f.right(), y))
        p.setPen(QPen(QColor("#FFFFFF"), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(f)
        p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        arm = min(18, f.width() / 3, f.height() / 3)
        inner = f.adjusted(2, 2, -2, -2)
        for x, dx in ((inner.left(), 1), (inner.right(), -1)):
            for y, dy in ((inner.top(), 1), (inner.bottom(), -1)):
                corner = QPainterPath(QPointF(x + dx * arm, y))
                corner.lineTo(x, y)
                corner.lineTo(x, y + dy * arm)
                p.drawPath(corner)


class Renderer(QObject):
    """Считает превью в стороне. Пока тянут ползунок, берётся только самый свежий заказ."""
    ready = Signal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lock = threading.Lock()
        self.order, self.busy = None, False

    def ask(self, token, image, look):
        with self.lock:
            self.order = (token, image, dict(look))
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        while True:
            with self.lock:
                order, self.order = self.order, None
                if order is None:
                    self.busy = False
                    return
            token, image, look = order
            try:
                result = photo.render(image, look)
            except Exception as problem:
                result = str(problem)
            try:
                self.ready.emit(token, result)
            except RuntimeError:  # окно уже закрыли
                return


class Onward(QWidget):
    """Меню «Дальше»: куда ещё можно отнести этот файл."""
    PLACES = {"cutout": ("Убрать фон", "Правки поедут вместе с фото"),
              "photo": ("Доработать в редакторе", "Кадр, цвет, зерно и фильтры"),
              "convert": ("Сменить формат", "JPG, PNG, WebP и другие"),
              "compress": ("Сжать", "Подогнать под нужный вес"),
              "phone": ("На телефон", "По Wi-Fi, без интернета и сжатия")}
    picked = Signal(str)

    class Row(QAbstractButton):
        def __init__(self, key, parent):
            super().__init__(parent)
            self.title, self.note = Onward.PLACES[key]
            self.setFixedSize(252, 48)
            self.setCursor(Qt.PointingHandCursor)
            self.setAttribute(Qt.WA_Hover)
            self.setFocusPolicy(Qt.TabFocus)
            self.setAccessibleName(f"{self.title}. {self.note}")

        def paintEvent(self, _):
            p = painter(self)
            if self.underMouse() or self.hasFocus():
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(QRectF(self.rect()), 18, 18)
            for y, face, color, text in ((7, font(12), "fg", self.title),
                                         (25, font(11, False), "mu", self.note)):
                p.setFont(face)
                p.setPen(QColor(T[color]))
                p.drawText(QRectF(16, y, 230, 17), Qt.AlignLeft | Qt.AlignVCenter, text)

    def __init__(self, keys, parent):
        super().__init__(parent)
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(2)
        self.rows = {}
        for key in keys:
            row = self.rows[key] = self.Row(key, self)
            row.clicked.connect(lambda _=False, key=key: self.choose(key))
            box.addWidget(row)
        self.setFixedSize(268, 16 + 50 * len(keys) - 2)
        self.hide()

    def choose(self, key):
        self.hide()
        self.picked.emit(key)

    def toggle(self, right, y, up=False):
        """Открыть у кнопки: right — правый край меню, y — верх (или низ, если up)."""
        if self.isVisible():
            return self.hide()
        top = y - self.height() if up else y
        left = max(right - self.width(), 8)
        self.move(left, top + 14)
        self.show()
        self.raise_()
        self.setFocus()
        animate(self, 14.0, 0.0, 280, lambda v: self.move(left, int(top + v)))

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24, 24)
