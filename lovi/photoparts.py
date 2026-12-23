"""Детали «Фоторедактора»: «Капсула», фильтры, окно с фото, рамка кадра и меню «Дальше»."""
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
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
        self.value, self.held, self.colors = self.start, False, None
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
        colors = self.colors or TINTS.get(self.key)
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
        if self.key == "th":
            shown = f"{self.value}°"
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


class ZoomBar(QWidget):
    """Плашка приближения на фото: минус, процент (клик — вписать), плюс."""
    out, into, fit = Signal(), Signal(), Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.percent, self.hover, self.hits = 100, "", []
        self.setFixedSize(150, 38)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Масштаб фото")

    def show_percent(self, zoom):
        self.percent = round(zoom * 100)
        self.update()

    def mouseMoveEvent(self, event):
        key = next((k for r, k in self.hits if r.contains(event.position())), "")
        if key != self.hover:
            self.hover = key
            self.update()

    def leaveEvent(self, _):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        for rect, key in self.hits:
            if rect.contains(event.position()):
                {"out": self.out, "in": self.into, "fit": self.fit}[key].emit()
        event.accept()

    def paintEvent(self, _):
        from .llm import lens
        p = painter(self)
        body = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        rim, base = QColor(T["fg"]), QColor(T["card"])   # цвета темы, а не вечно светлая плашка
        rim.setAlphaF(.16)
        base.setAlphaF(.92)
        p.setPen(QPen(rim, 1))
        p.setBrush(base)
        p.drawRoundedRect(body, 19, 19)
        self.hits = [(QRectF(4, 4, 30, 30), "out"), (QRectF(116, 4, 30, 30), "in"),
                     (QRectF(36, 4, 78, 30), "fit")]
        for rect, key in self.hits:
            if self.hover == key:
                p.setPen(Qt.NoPen)
                over = QColor(T["fg"])
                over.setAlphaF(.12)
                p.setBrush(over)
                p.drawRoundedRect(rect, 15, 15)
        ink = QColor(T["fg"])
        lens.draw(p, "minus", self.hits[0][0].center(), 16, ink, 2.0)
        lens.draw(p, "plus", self.hits[1][0].center(), 16, ink, 2.0)
        p.setFont(font(12, True))
        p.setPen(ink)
        p.drawText(self.hits[2][0], Qt.AlignCenter, f"{self.percent}%")


class BandBar(QWidget):
    """Ряд цветных точек: какой из восьми цветов (или зону) правим. Выбранная в кольце."""
    picked = Signal(int)

    def __init__(self, colors, names, parent=None):
        super().__init__(parent)
        self.colors, self.names, self.index, self.hover = colors, names, 0, -1
        self.setFixedSize(WIDE, 34)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Цвет для правки")

    def spot(self, i):
        step = self.width() / len(self.colors)
        return QPointF(step * (i + .5), self.height() / 2)

    def select(self, i):
        self.index = i
        self.update()

    def at(self, point):
        return min(len(self.colors) - 1, max(0, int(point.x() / (self.width() / len(self.colors)))))

    def mouseMoveEvent(self, event):
        i = self.at(event.position())
        if i != self.hover:
            self.hover = i
            self.setToolTip(self.names[i])
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.index = self.at(event.position())
            self.update()
            self.picked.emit(self.index)

    def paintEvent(self, _):
        p = painter(self)
        for i, colour in enumerate(self.colors):
            c = self.spot(i)
            on = i == self.index
            radius = 9 if on or i == self.hover else 7.5
            if on:
                p.setPen(QPen(QColor(T["fg"]), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, 12.5, 12.5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawEllipse(c, radius, radius)


class Curve(QWidget):
    """Кривая поверх гистограммы. Щелчок ставит точку, двойной убирает, крайние ходят только по высоте."""
    changed = Signal(object)          # точки ((x, y), …) от 0 до 255
    COLOURS = (None, "#E5483B", "#3FA650", "#3D7BFF")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.points, self.channel, self.hist, self.grab, self.near = list(photo.LINE), 0, None, None, None
        self.setFixedSize(WIDE, 138)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Кривая тонов")
        self.setToolTip("Потяни линию: справа света, слева тени.\nДвойной щелчок по точке убирает её")

    def box(self):
        return QRectF(8, 8, self.width() - 16, self.height() - 16)

    def show_line(self, points, channel):
        if self.grab is None:
            self.points = [tuple(p) for p in points]
        self.channel = channel
        self.update()

    def show_hist(self, image):
        """Гистограмма того, что на экране: общая и по каналам."""
        import numpy
        data = numpy.asarray(image.convert("RGBA"))
        step = max(1, int((data.shape[0] * data.shape[1] / 90000) ** .5))
        data = data[::step, ::step].reshape(-1, 4)
        data = data[data[:, 3] > 128][:, :3].astype(numpy.float32)
        rows = [data @ numpy.array([.299, .587, .114], numpy.float32), data[:, 0], data[:, 1], data[:, 2]]
        out = []
        for row in rows:
            counts = numpy.histogram(row, 64, (0, 256))[0].astype(numpy.float32) ** .5
            counts = numpy.convolve(counts, (.25, .5, .25), "same")
            most = float(numpy.sort(counts)[-3]) if len(row) else 0
            out.append(numpy.clip(counts / most, 0, 1) if most else counts)
        self.hist = out
        self.update()

    def spot(self, point):
        box = self.box()
        return QPointF(box.left() + point[0] / 255 * box.width(), box.bottom() - point[1] / 255 * box.height())

    def value(self, at):
        box = self.box()
        return (int(round(min(max((at.x() - box.left()) / box.width(), 0), 1) * 255)),
                int(round(min(max((box.bottom() - at.y()) / box.height(), 0), 1) * 255)))

    def under(self, at):
        for i, point in enumerate(self.points):
            away = self.spot(point) - at
            if away.x() ** 2 + away.y() ** 2 < 130:
                return i
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        i = self.under(event.position())
        if i is None:
            x, y = self.value(event.position())
            if len(self.points) >= 10 or any(abs(x - p[0]) < 8 for p in self.points):
                return
            self.points = sorted([*self.points, (x, y)])
            i = self.points.index((x, y))
            self.changed.emit(tuple(self.points))
        self.grab = i
        self.update()

    def mouseMoveEvent(self, event):
        if self.grab is None:
            near = self.under(event.position())
            if near != self.near:
                self.near = near
                self.update()
            return
        x, y = self.value(event.position())
        i, last = self.grab, len(self.points) - 1
        x = 0 if i == 0 else 255 if i == last else min(max(x, self.points[i - 1][0] + 6), self.points[i + 1][0] - 6)
        if (x, y) != self.points[i]:
            self.points[i] = (x, y)
            self.changed.emit(tuple(self.points))
            self.update()

    def mouseReleaseEvent(self, _):
        self.grab = None
        self.update()

    def mouseDoubleClickEvent(self, event):
        i = self.under(event.position())
        if i is not None:
            self.grab = None
            if 0 < i < len(self.points) - 1:
                del self.points[i]
            else:                            # крайнюю убрать нельзя: возвращаем на место
                self.points[i] = photo.LINE[0 if i == 0 else 1]
            self.changed.emit(tuple(self.points))
            self.update()

    def leaveEvent(self, _):
        self.near = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = self.box()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        own = QColor(self.COLOURS[self.channel] or T["fg"])
        if self.hist is not None:
            shape = QPainterPath(QPointF(box.left(), box.bottom()))
            row = self.hist[self.channel]
            for i, v in enumerate(row):
                shape.lineTo(box.left() + (i + .5) / len(row) * box.width(), box.bottom() - float(v) * box.height() * .92)
            shape.lineTo(box.right(), box.bottom())
            shade = QColor(own)
            shade.setAlpha(38)
            p.setBrush(shade)
            p.drawPath(shape)
        thin = QColor(T["fg"])
        thin.setAlpha(26)
        p.setPen(QPen(thin, 1))
        for k in (1, 2, 3):
            p.drawLine(QPointF(box.left() + box.width() * k / 4, box.top()), QPointF(box.left() + box.width() * k / 4, box.bottom()))
            p.drawLine(QPointF(box.left(), box.top() + box.height() * k / 4), QPointF(box.right(), box.top() + box.height() * k / 4))
        line = photo.bend(self.points)
        path = QPainterPath()
        for i in range(0, 1024, 8):
            at = self.spot((i / 1023 * 255, float(line[i])))
            path.moveTo(at) if i == 0 else path.lineTo(at)
        path.lineTo(self.spot((255, float(line[-1]))))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(own, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        for i, point in enumerate(self.points):
            hot = i in (self.grab, self.near)
            p.setPen(QPen(own, 2))
            p.setBrush(QColor(T["ac"] if hot else T["card"]))
            p.drawEllipse(self.spot(point), 5.5 if hot else 4.5, 5.5 if hot else 4.5)


class FilterTile(QAbstractButton):
    gone = Signal()                   # правый щелчок по своему фильтру

    def __init__(self, index, parent=None, name=""):
        super().__init__(parent)
        self.index, self.name, self.own = index, name or photo.FILTERS[index][0], bool(name)
        self.pix = QPixmap()
        self.setCheckable(True)
        self.setFixedSize(70, 74)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName("Фильтр " + self.name)
        if self.own:
            self.setToolTip(self.name + "\nПравый щелчок: удалить")

    def contextMenuEvent(self, _):
        if self.own:
            self.gone.emit()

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
        p.drawText(QRectF(0, 56, 70, 16), Qt.AlignCenter, p.fontMetrics().elidedText(self.name, Qt.ElideRight, 68))


class PhotoView(QWidget):
    """Окно с фото: колесо — приближение к точке под курсором, перетаскивание — сдвиг."""
    picked = Signal(float, float)   # пипетка: где на снимке щёлкнули, доли от 0 до 1
    zoomed = Signal()          # масштаб или сдвиг изменились (после паузы — докрутить чёткость)
    MOST = 8.0

    def __init__(self, parent):
        super().__init__(parent)
        self.pix = QPixmap()
        self.zoom, self.pan, self.grab, self.can_drag = 1.0, QPointF(0, 0), None, True
        self.picking = False          # щелчок не двигает фото, а берёт с него цвет
        self.setAccessibleName("Фото")
        self.setMouseTracking(True)
        self.calm = QTimer(self)
        self.calm.setSingleShot(True)
        self.calm.timeout.connect(self.zoomed.emit)

    checks = None   # плитка шахматки под прозрачным фоном: одна на все кадры

    def show_pix(self, pix):
        self.pix = pix
        self.update()

    def fit_area(self):
        if self.pix.isNull():
            return QRectF()
        k = min(self.width() / self.pix.width(), self.height() / self.pix.height())
        w, h = self.pix.width() * k, self.pix.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def area(self):
        """Где на виджете лежит фото (пусто, пока фото нет) с учётом приближения."""
        fit = self.fit_area()
        if fit.isEmpty() or self.zoom == 1.0:
            return fit
        w, h = fit.width() * self.zoom, fit.height() * self.zoom
        return QRectF(self.width() / 2 - w / 2 + self.pan.x(), self.height() / 2 - h / 2 + self.pan.y(),
                      w, h)

    def keep_inside(self):
        """Фото не уезжает из окна: у края приближенного кадра остаётся край окна."""
        fit = self.fit_area()
        if fit.isEmpty():
            return
        room_x = max(0.0, (fit.width() * self.zoom - self.width()) / 2)
        room_y = max(0.0, (fit.height() * self.zoom - self.height()) / 2)
        self.pan = QPointF(min(max(self.pan.x(), -room_x), room_x),
                           min(max(self.pan.y(), -room_y), room_y))

    def set_zoom(self, value, around=None):
        """Приблизить до value, оставив точку around (в координатах окна) на месте."""
        value = min(max(value, 1.0), self.MOST)
        if self.pix.isNull() or value == self.zoom:
            return
        around = around if around is not None else QPointF(self.width() / 2, self.height() / 2)
        before = self.area()
        ux = (around.x() - before.left()) / max(before.width(), 1)
        uy = (around.y() - before.top()) / max(before.height(), 1)
        self.zoom = value
        fit = self.fit_area()
        w, h = fit.width() * value, fit.height() * value
        self.pan = QPointF(around.x() - ux * w - (self.width() / 2 - w / 2),
                           around.y() - uy * h - (self.height() / 2 - h / 2))
        self.keep_inside()
        self.update()
        self.zoomed_now()

    def zoomed_now(self):
        self.parentWidget().update_zoom() if hasattr(self.parentWidget(), "update_zoom") else None
        self.calm.start(260)

    def reset_zoom(self):
        self.zoom, self.pan = 1.0, QPointF(0, 0)
        self.update()
        self.zoomed_now()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if steps:
            self.set_zoom(self.zoom * 1.18 ** steps, event.position())
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.reset_zoom() if self.zoom > 1.0 else self.set_zoom(2.5, event.position())

    def mousePressEvent(self, event):
        if self.picking and event.button() == Qt.LeftButton:
            area = self.area()
            x = (event.position().x() - area.left()) / max(area.width(), 1)
            y = (event.position().y() - area.top()) / max(area.height(), 1)
            if 0 <= x <= 1 and 0 <= y <= 1:
                self.picked.emit(x, y)
            return
        left = event.button() == Qt.LeftButton and self.can_drag
        if self.zoom > 1.0 and (left or event.button() in (Qt.MiddleButton, Qt.RightButton)):
            self.grab = (event.position(), QPointF(self.pan))
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.grab:
            start, pan = self.grab
            self.pan = pan + (event.position() - start)
            self.keep_inside()
            self.update()
            self.zoomed_now()
        elif self.picking:
            self.setCursor(Qt.CrossCursor)
        elif self.zoom > 1.0 and self.can_drag:
            self.setCursor(Qt.OpenHandCursor)

    def mouseReleaseEvent(self, _):
        if self.grab:
            self.grab = None
            self.setCursor(Qt.OpenHandCursor if self.zoom > 1.0 and self.can_drag else Qt.ArrowCursor)

    def resizeEvent(self, event):
        self.keep_inside()
        super().resizeEvent(event)

    def paintEvent(self, _):
        if self.pix.isNull():
            return
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        area = self.area()
        w, h = area.width(), area.height()
        shape = QPainterPath()
        shape.addRoundedRect(area, 18, 18)
        window = QPainterPath()
        window.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipPath(shape.intersected(window))
        if self.pix.hasAlphaChannel():  # под прозрачным фоном шахматка: одной кистью-плиткой
            tile = PhotoView.checks
            if tile is None:
                tile = PhotoView.checks = QPixmap(24, 24)
                tile.fill(QColor("#FFFFFF"))
                q = QPainter(tile)
                q.fillRect(0, 0, 12, 12, QColor("#D9D6D2"))
                q.fillRect(12, 12, 12, 12, QColor("#D9D6D2"))
                q.end()
            p.save()
            p.setBrushOrigin(area.topLeft())
            p.fillRect(area, QBrush(tile))
            p.restore()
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
