"""Заливка в «Фоторедакторе»: выделил область — на фото появился остров, нажал — рой, свечение
и заплатка. Сейчас «Убрать» работает на LaMa (та же нейросеть, что у ластика), остальное — позже."""
import math
import random

import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBitmap, QColor, QConicalGradient, QFontMetricsF, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QRegion,
                           QTransform)
from PySide6.QtWidgets import QLineEdit, QWidget

from . import stats, toolwork
from .llm import lens
from .neural import inpaint
from .parts import font
from .widgets import T
from .viewers import sheet

RAINBOW = ("#ff5fa2", "#ff9a3c", "#ffd23f", "#43e0a4", "#3fa9ff", "#8a5bff", "#ff5fa2")
GLOW_SIDE = 360          # по какой стороне считаем свечение: хватает для мягкого ореола
OUT = QEasingCurve(QEasingCurve.OutBack)
SOFT = QEasingCurve(QEasingCurve.InOutCubic)


def ease(x, curve=SOFT):
    return curve.valueForProgress(max(0.0, min(1.0, x)))


def rainbow(angle, alpha=1.0):
    """Радужный конус, который крутится по кругу."""
    grad = QConicalGradient(0, 0, angle)
    for i, name in enumerate(RAINBOW):
        colour = QColor(name)
        colour.setAlphaF(alpha)
        grad.setColorAt(i / (len(RAINBOW) - 1), colour)
    return grad


def gray(image):
    """QImage Grayscale8 → numpy (высота, ширина) без хвостов строки."""
    image = image.convertToFormat(QImage.Format_Grayscale8)
    rows = np.asarray(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width()].copy()


def white(alpha):
    """Альфа (0..1, высота×ширина) → QImage белого цвета с этой прозрачностью."""
    a = np.ascontiguousarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    rgba = np.stack([a, a, a, a], axis=-1)           # предумноженный белый
    return QImage(rgba.data, a.shape[1], a.shape[0], a.shape[1] * 4,
                  QImage.Format_RGBA8888_Premultiplied).copy()


class FillLayer(QWidget):
    """Прозрачный слой над фото: рисует выделение, свечение, рой и проявление заплатки."""
    selected = Signal(bool)      # есть ли что заливать
    finished = Signal(object)    # проявление закончилось: заплатка легла на фото
    sized = Signal(int)          # колесом изменили кисть

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.tool, self.size, self.rubber = "lasso", 36, False   # rubber: убирать из выделения
        self.mask = None                 # QImage Grayscale8 размером с превью
        self.alpha = None                # свечение вокруг выделения
        self.inside = None               # numpy bool: где рой
        self.bounds = None               # (x0, y0, x1, y1) в точках превью
        self.phase = "idle"              # idle | busy | reveal
        self.start, self.result_at, self.patch, self.payload = 0.0, 0.0, None, None
        self.trail, self.origin, self.here, self.drawing = [], None, QPointF(), False
        self.parts = []
        self.heavy = False               # выделено больше, чем нейросеть дорисует прилично
        self.shape = QPainterPath()      # выделение векторами в точках превью: чёткое при любом зуме
        self.stroke = []                 # точки текущего мазка кисти (в точках превью)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.hide()

    # --- состояние ---
    def open(self, size):
        """size — размер превью в точках."""
        self.mask = QImage(size[0], size[1], QImage.Format_Grayscale8)
        self.mask.fill(0)
        self.alpha = self.inside = self.bounds = None
        self.shape = QPainterPath()
        self.phase, self.patch = "idle", None
        self.setGeometry(self.view.rect())
        self.show()
        self.raise_()
        self.clock.start(16)

    def close_layer(self):
        self.clock.stop()
        self.hide()
        self.mask = None

    def has(self):
        return self.mask is not None and self.bounds is not None

    def clear(self):
        if self.mask is not None:
            self.mask.fill(0)
        self.shape = QPainterPath()
        self.alpha = self.inside = self.bounds = None
        self.parts = []
        self.selected.emit(False)
        self.update()

    def set_mask(self, picture):
        """Выделение целиком из PIL-маски (L) размером с превью, например найденное словами."""
        data = np.ascontiguousarray(np.asarray(picture.convert("L").resize(
            (self.mask.width(), self.mask.height()), Image.BILINEAR), np.uint8))
        self.mask = QImage(data.data, data.shape[1], data.shape[0], data.shape[1],
                           QImage.Format_Grayscale8).copy()
        self.shape = outline_of(data > 110)
        self.measure()

    def clear_quiet(self):
        """Снять выделение, не трогая остров (после заливки он показывает «Готово»)."""
        if self.mask is not None:
            self.mask.fill(0)
        self.shape = QPainterPath()
        self.alpha = self.inside = self.bounds = None
        self.parts = []
        self.update()

    def full_mask(self, size):
        """Выделение в размере исходного фото: белое — стереть. Рисуем векторы сразу в полный
        размер, поэтому край маски чёткий, а не растянутый из превью."""
        if self.shape.isEmpty():
            small = Image.fromarray(gray(self.mask), "L")
            return small.resize(size, Image.BILINEAR)
        big = QImage(size[0], size[1], QImage.Format_Grayscale8)
        big.fill(0)
        paint = QPainter(big)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.scale(size[0] / self.mask.width(), size[1] / self.mask.height())
        paint.fillPath(self.shape, QColor(255, 255, 255))
        paint.end()
        return Image.fromarray(gray(big), "L")

    # --- перевод координат ---
    def frame(self):
        return self.view.area()

    def to_image(self, point):
        area = self.frame()
        if area.isEmpty() or self.mask is None:
            return QPointF()
        k = self.mask.width() / area.width()
        return QPointF((point.x() - area.left()) * k, (point.y() - area.top()) * k)

    # --- мышь ---
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return event.ignore()     # правая и средняя кнопки двигают приближенное фото
        if self.phase != "idle" or self.mask is None:
            return
        self.drawing, self.here = True, event.position()
        self.origin, self.trail = event.position(), [event.position()]
        self.stroke = []
        if self.tool == "brush":
            self.dab(event.position())
        self.update()

    def mouseMoveEvent(self, event):
        if event.buttons() & (Qt.MiddleButton | Qt.RightButton):
            return event.ignore()
        self.here = event.position()
        if self.drawing:
            if self.tool == "lasso":
                self.trail.append(event.position())
            elif self.tool == "brush":
                self.dab(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        if not self.drawing:
            return event.ignore()
        self.drawing = False
        paint = QPainter(self.mask)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.setPen(Qt.NoPen)
        paint.setBrush(QColor(0, 0, 0) if self.rubber else QColor(255, 255, 255))
        piece = QPainterPath()
        if self.tool == "lasso" and len(self.trail) > 3:
            piece.addPolygon(QPolygonF([self.to_image(p) for p in self.trail]))
            piece.closeSubpath()
        elif self.tool == "rect":
            a, b = self.to_image(self.origin), self.to_image(event.position())
            box = QRectF(a, b).normalized()
            if box.width() > 6 and box.height() > 6:
                piece.addRoundedRect(box, 5, 5)
        elif self.tool == "brush" and self.stroke:
            piece = brush_path(self.stroke, self.size * self.mask.width() / max(1.0, self.frame().width()))
        if not piece.isEmpty() and self.tool != "brush":
            paint.drawPath(piece)
        paint.end()
        if not piece.isEmpty():
            self.shape = (self.shape.subtracted(piece) if self.rubber else self.shape.united(piece)).simplified()
        self.trail, self.origin, self.stroke = [], None, []
        if self.rubber and not (gray(self.mask) > 0).any():
            return self.clear()
        self.measure()

    def dab(self, point):
        """Мазок кисти сразу в маску."""
        area = self.frame()
        paint = QPainter(self.mask)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.setPen(Qt.NoPen)
        paint.setBrush(QColor(0, 0, 0) if self.rubber else QColor(255, 255, 255))
        k = self.mask.width() / max(1.0, area.width())
        centre = self.to_image(point)
        if self.stroke:      # между событиями мыши — сплошная полоса, а не бусы из кругов
            paint.setPen(QPen(paint.brush().color(), self.size * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            paint.drawLine(self.stroke[-1], centre)
            paint.setPen(Qt.NoPen)
        paint.drawEllipse(centre, self.size * k / 2, self.size * k / 2)
        paint.end()
        self.stroke.append(centre)

    def wheelEvent(self, event):
        if self.tool == "brush" and event.modifiers() & Qt.AltModifier:
            self.size = max(10, min(120, self.size + (4 if event.angleDelta().y() > 0 else -4)))
            self.sized.emit(self.size)
            self.update()
        else:
            event.ignore()      # колесо приближает фото под слоем

    # --- обсчёт выделения ---
    def measure(self):
        """После каждого мазка: рамка, ореол, точки для роя."""
        data = gray(self.mask) > 0
        if not data.any():
            return self.clear()
        ys, xs = np.where(data)
        self.bounds = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        h, w = data.shape
        k = GLOW_SIDE / max(w, h)
        small = Image.fromarray((data * 255).astype(np.uint8), "L").resize(
            (max(8, round(w * k)), max(8, round(h * k))), Image.BILINEAR)
        base = np.asarray(small, dtype=np.float32) / 255
        wide = np.asarray(small.filter(ImageFilter.GaussianBlur(GLOW_SIDE * .028)), np.float32) / 255
        tight = np.asarray(small.filter(ImageFilter.GaussianBlur(GLOW_SIDE * .008)), np.float32) / 255
        halo = np.minimum(1.0, np.maximum(wide * 1.6, tight))
        self.alpha = white(np.clip(halo * (1 - base) + .2 * base, 0, 1))
        self.inside = data
        self.heavy = inpaint.too_big(data)
        self.parts = [(random.random() * 6.283, math.sqrt(random.random()), .5 + random.random() * 1.4,
                       random.random() * 2 - 1) for _ in range(240)]
        self.selected.emit(True)
        self.update()

    # --- ход работы ---
    def begin(self):
        self.phase, self.start = "busy", _now()

    def abort(self):
        self.phase = "idle"
        self.patch = None

    def reveal(self, picture, payload):
        """Нейросеть закончила: заплатка проявляется, рой разлетается, потом finished."""
        w, h = self.mask.width(), self.mask.height()
        fresh = picture.convert("RGB").resize((w, h), Image.LANCZOS)
        feather = Image.fromarray(gray(self.mask), "L").filter(
            ImageFilter.GaussianBlur(max(2.0, max(w, h) * .006)))
        rgba = np.dstack([np.asarray(fresh), np.asarray(feather)]).astype(np.uint8)
        rgba[..., :3] = (rgba[..., :3].astype(np.uint16) * rgba[..., 3:4] // 255).astype(np.uint8)
        rgba = np.ascontiguousarray(rgba)
        self.patch = QImage(rgba.data, w, h, w * 4, QImage.Format_RGBA8888_Premultiplied).copy()
        self.payload, self.phase, self.result_at = payload, "reveal", _now()

    # --- рисование ---
    def paintEvent(self, _):
        if self.mask is None:
            return
        area = self.frame()
        if area.isEmpty():
            return
        t = _now()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        power, sparks = .55, 0.0
        if self.phase == "busy":
            e = t - self.start
            power = (.75 + .25 * math.sin(e * 4)) * ease(e / .9)
        elif self.phase == "reveal":
            u = t - self.result_at
            power = (.85 + .15 * math.sin(u * 4)) * (1 - ease((u - 1.2) / 1.0))
            sparks = u
            if self.patch is not None:
                p.setOpacity(ease(u / 1.8))
                p.drawImage(area, self.patch)
                p.setOpacity(1)
            if u > 2.7:
                self.phase, self.patch = "idle", None
                payload, self.payload = self.payload, None
                QTimer.singleShot(0, lambda: self.finished.emit(payload))
        if self.bounds is not None and self.phase == "idle":
            self.crisp(p, area, t)
        if self.alpha is not None and self.bounds is not None and self.phase != "idle":
            self.glow(p, area, t, power)
            if self.phase == "busy":
                self.swarm(p, area, t - self.start, 1.0)
            elif self.phase == "reveal":
                self.swarm(p, area, t - self.result_at + 3.2, max(0.0, 1 - sparks / 1.4))
                self.finale(p, area, sparks)
        if self.drawing:
            self.live(p, t)
        elif self.tool == "brush" and self.phase == "idle" and self.underMouse():
            p.setPen(QPen(QColor(255, 255, 255, 230), 1.6, Qt.DashLine if self.rubber else Qt.SolidLine))
            p.setBrush(QColor(255, 255, 255, 40))
            p.drawEllipse(self.here, self.size / 2, self.size / 2)
        p.end()

    def crisp(self, p, area, t):
        """Выделение как в настоящем редакторе: лёгкая заливка и тонкий бегущий контур. Векторы,
        поэтому при любом приближении край ровный."""
        if self.shape.isEmpty():
            return
        k = area.width() / self.mask.width()
        path = QTransform(k, 0, 0, k, area.left(), area.top()).map(self.shape)
        tint = QColor(T["bad"] if self.heavy else T["ac"])
        tint.setAlpha(110 if self.heavy else 46)
        p.save()
        p.fillPath(path, tint)
        p.setBrush(Qt.NoBrush)
        glow = QConicalGradient(area.center(), -t * 40 % 360)
        for i, name in enumerate(RAINBOW):
            colour = QColor(name)
            colour.setAlphaF(.32)
            glow.setColorAt(i / (len(RAINBOW) - 1), colour)
        p.setPen(QPen(glow, 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(QColor(0, 0, 0, 150), 1.6))
        p.drawPath(path)
        ants = QPen(QColor(255, 255, 255, 240), 1.6, Qt.CustomDashLine, Qt.FlatCap, Qt.RoundJoin)
        ants.setDashPattern([4, 4])
        ants.setDashOffset(-t * 14 % 8)
        p.setPen(ants)
        p.drawPath(path)
        p.restore()

    def glow(self, p, area, t, power):
        w, h = self.alpha.width(), self.alpha.height()
        layer = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        layer.fill(0)
        q = QPainter(layer)
        q.translate(w / 2, h / 2)
        q.fillRect(QRectF(-w / 2, -h / 2, w, h), rainbow(-t * 63 % 360))
        q.resetTransform()
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.drawImage(0, 0, self.alpha)
        q.end()
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.setOpacity(max(0.0, min(1.0, power)))
        p.drawImage(area, layer)
        p.drawImage(area, layer)
        p.restore()

    def swarm(self, p, area, e, fade):
        """Частицы кружат внутри выделения; в финале растворяются."""
        if fade <= 0 or self.inside is None:
            return
        x0, y0, x1, y1 = self.bounds
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        h, w = self.inside.shape
        k = area.width() / w
        p.setPen(Qt.NoPen)
        for a, d, speed, z in self.parts:
            ang = a + e * speed * (1 + d)
            span = .72 + .28 * math.sin(e * 2.4 + d * 6)
            x, y = cx + math.cos(ang) * rx * d * span, cy + math.sin(ang * 1.3) * ry * d * span
            if not (0 <= x < w and 0 <= y < h and self.inside[int(y), int(x)]):
                continue
            depth = (z + 1) / 2
            p.setBrush(QColor(255, 255, 255, int(255 * fade * (.3 + .6 * depth))))
            r = 1.2 + 2.2 * depth
            p.drawEllipse(QPointF(area.left() + x * k, area.top() + y * k), r, r)

    def finale(self, p, area, u):
        """Цветные искры разлетаются от центра, по заплатке проходит мягкая волна."""
        u = (u - 1.0) / 1.5
        if u <= 0 or u >= 1:
            return
        x0, y0, x1, y1 = self.bounds
        k = area.width() / self.mask.width()
        cx, cy = area.left() + (x0 + x1) / 2 * k, area.top() + (y0 + y1) / 2 * k
        rx, ry = (x1 - x0) / 2 * k, (y1 - y0) / 2 * k
        big = max(rx, ry, 20)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        p.setPen(Qt.NoPen)
        for i in range(46):
            a = i / 46 * 6.283 + i * .7
            d = big * (.25 + .7 * u) * (.6 + .4 * ((i * 37) % 10) / 10)
            colour = QColor.fromHslF(((i * 40) % 360) / 360, .95, .75, max(0.0, 1 - u) * .9)
            p.setBrush(colour)
            r = 2.6 * (1 - u) + .6
            p.drawEllipse(QPointF(cx + math.cos(a) * d * rx / big, cy + math.sin(a) * d * ry / big), r, r)
        p.restore()

    def live(self, p, t):
        """Радужный след за курсором, пока человек обводит."""
        angle = -t * 63 % 360
        path = QPainterPath()
        if self.tool == "lasso" and self.trail:
            path.moveTo(self.trail[0])
            for point in self.trail[1:]:
                path.lineTo(point)
        elif self.tool == "rect" and self.origin is not None:
            path.addRoundedRect(QRectF(self.origin, self.here).normalized(), 6, 6)
        elif self.tool == "brush":
            path.addEllipse(self.here, self.size / 2, self.size / 2)
        p.save()
        for width, alpha in ((16, .12), (10, .22), (4.5, .9)):
            gradient = QConicalGradient(self.width() / 2, self.height() / 2, angle)
            for i, name in enumerate(RAINBOW):
                colour = QColor(name)
                colour.setAlphaF(alpha)
                gradient.setColorAt(i / (len(RAINBOW) - 1), colour)
            p.setPen(QPen(gradient, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()


def brush_path(points, width):
    """Мазок кисти контуром: линия с круглыми концами нужной толщины."""
    line = QPainterPath(points[0])
    if len(points) == 1:
        line.addEllipse(points[0], width / 2, width / 2)
        return line
    for point in points[1:]:
        line.lineTo(point)
    pen = QPainterPathStroker()
    pen.setWidth(max(1.0, width))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen.createStroke(line).simplified()


def outline_of(inside, side=640):
    """Растровое выделение (numpy bool) → контур QPainterPath в тех же точках. Для скорости
    контур строится по уменьшенной копии и растягивается обратно."""
    high, wide = inside.shape
    k = min(1.0, side / max(high, wide))
    small = Image.fromarray((inside * 255).astype(np.uint8), "L")
    if k < 1:
        small = small.resize((max(1, round(wide * k)), max(1, round(high * k))), Image.BILINEAR)
    bits = np.ascontiguousarray((np.asarray(small) > 127).astype(np.uint8) * 255)
    image = QImage(bits.data, bits.shape[1], bits.shape[0], bits.shape[1], QImage.Format_Grayscale8).copy()
    mono = image.convertToFormat(QImage.Format_Mono, Qt.ThresholdDither)
    mono.invertPixels()    # в QBitmap единица — закрашено
    path = QPainterPath()
    path.addRegion(QRegion(QBitmap.fromImage(mono)))
    path = path.simplified()
    return QTransform.fromScale(wide / bits.shape[1], high / bits.shape[0]).map(path)


def _now():
    import time
    return time.monotonic()


def star(path, cx, cy, r):
    """Четырёхлучевая звезда с вогнутыми сторонами."""
    path.moveTo(cx, cy - r)
    for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
        pass
    k = r * .16
    path.cubicTo(cx + k, cy - k, cx + k, cy - k, cx + r, cy)
    path.cubicTo(cx + k, cy + k, cx + k, cy + k, cx, cy + r)
    path.cubicTo(cx - k, cy + k, cx - k, cy + k, cx - r, cy)
    path.cubicTo(cx - k, cy - k, cx - k, cy - k, cx, cy - r)
    path.closeSubpath()


def sparkle(p, centre, size, colour):
    """Заливная «искра»: большая звезда и маленькая рядом. Читается и на 16 px."""
    r = size / 2
    big = QPainterPath()
    star(big, centre.x() - r * .12, centre.y() + r * .1, r * .78)
    small = QPainterPath()
    star(small, centre.x() + r * .6, centre.y() - r * .62, r * .36)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(colour), size * .06, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(colour))
    p.drawPath(big)
    p.drawPath(small)
    p.restore()


def solid(p, box, radius):
    """Сплошная плашка цвета карточек программы, с мягкой тенью."""
    p.save()
    p.setPen(Qt.NoPen)
    inner = box.adjusted(1, 1, -1, -3)
    for i, alpha in enumerate((10, 14, 18)):
        p.setBrush(QColor(20, 12, 6, alpha))
        p.drawRoundedRect(inner.adjusted(-3 + i, 3 - i, 3 - i, 5 - i), radius, radius)
    p.setBrush(QColor(T["card"]))
    p.setPen(QPen(QColor(T["line"]), 1))
    p.drawRoundedRect(inner, radius, radius)
    p.restore()


# --- остров ----------------------------------------------------------------------------------
PRESETS = (("rm", "rubber", "Убрать"),)   # «Фон» и «Заменить» по тексту убраны (п.9): остался LaMa


class Island(QWidget):
    """Стеклянная капсула на фото. Состояния: choose → busy → done. Рисуется целиком сама."""
    go = Signal()
    stop = Signal()
    clear = Signal()
    revert = Signal()
    again = Signal()           # «Ещё»: тот же выбор другим вариантом
    picked = Signal(str)       # выбрали «Убрать», «Фон» или «Заменить»
    soon = Signal(str)         # нажали то, чего ещё нет
    models = Signal(QPointF)   # нажали на модель: где показать меню (глобально)

    HEIGHT = 56

    def __init__(self, parent):
        super().__init__(parent)
        self.state, self.shown = "choose", False
        self.preset, self.thumb_from, self.thumb_at = "rm", 0.0, -1.0
        self.change_at, self.came_at = -1.0, -1.0
        self.share, self.caption = 0.0, ""
        self.model = ""
        self.hits = []
        self.prompt = QLineEdit(self)   # что нарисовать: нужно только для «Фон» и «Заменить»
        self.prompt.setFrame(False)
        self.prompt.setMaxLength(240)
        self.prompt.setStyleSheet("QLineEdit { background: transparent; border: none; "
                                  "color: #1c1917; font-size: 13px; font-weight: 600; "
                                  "selection-background-color: #c9b8ff; }")
        self.prompt.returnPressed.connect(self.go.emit)
        self.prompt.hide()
        self.hover = ""
        self.centre, self.bottom = 0, 0
        self.width_now, self.width_from, self.width_to, self.width_at = 300.0, 300.0, 300.0, 0.0
        self.setMouseTracking(True)
        self.setFixedHeight(self.HEIGHT)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- размеры ---
    def label_width(self, text):
        return QFontMetricsF(font(12, True)).horizontalAdvance(text)

    def wide_for(self, state):
        if state == "busy":
            return 8 + 36 + 150 + 82 + 8
        if state == "done":
            return 8 + 36 + 70 + (86 if self.generative() else 0) + 126 + 8
        return 8 + (self.MANY if self.heavy else self.GO) + 6 + 34 + 8

    FREE = 196   # поле «что нарисовать»
    GO = 116     # кнопка «Убрать»
    MANY = 292   # вместо неё, когда выделено слишком много
    heavy = False

    def generative(self):
        return False   # генерации по описанию больше нет

    def sync_field(self):
        """Поле описания видно только когда выбрана заливка по тексту и остров ждёт выбора."""
        want = self.generative() and self.state == "choose" and self.shown
        if want != self.prompt.isVisible():
            self.prompt.setVisible(want)
            if want:
                self.prompt.setPlaceholderText("Фон по смыслу" if self.preset == "bg"
                                               else "Чем заменить?")

    def seg_width(self):
        return 16 + sum(40 + (self.label_width(n) + 8 if k == self.preset else 0) for k, _, n in PRESETS)

    def settle(self, state=None, instant=False):
        if state and state != self.state:
            self.state, self.change_at = state, _now()
        self.sync_field()
        self.width_from, self.width_to, self.width_at = self.width_now, float(self.wide_for(self.state)), _now()
        if instant:
            self.width_now = self.width_to
        self.place()
        self.clock.start(16)

    def place(self):
        self.setFixedWidth(int(round(self.width_now)))
        self.move(int(self.centre - self.width_now / 2), int(self.bottom - self.HEIGHT))

    def anchor(self, centre, bottom):
        self.centre, self.bottom = centre, bottom
        self.place()

    def show_island(self, on):
        if on == self.shown:
            return
        self.shown, self.came_at = on, _now()
        self.sync_field()
        if on:
            self.width_now = self.width_to = float(self.wide_for(self.state))
            self.place()
            self.show()
            self.raise_()
        self.clock.start(16)

    def tick(self):
        t = _now()
        if abs(self.width_now - self.width_to) > .4:
            k = ease((t - self.width_at) / .5, OUT)
            self.width_now = self.width_from + (self.width_to - self.width_from) * k
            self.place()
        if not self.shown and t - self.came_at > .4:
            self.hide()
            self.clock.stop()
            return
        self.update()

    def pick(self, key):
        if key == self.preset:
            return
        self.thumb_from = self.thumb_x(self.preset)
        self.preset, self.thumb_at = key, _now()
        self.settle()
        self.picked.emit(key)
        if self.generative() and self.state == "choose":
            self.prompt.setFocus()

    def thumb_x(self, key):
        x = 8 + 8
        for k, _, name in PRESETS:
            if k == key:
                return x
            x += 40 + (self.label_width(name) + 8 if k == self.preset else 0)
        return x

    # --- рисование ---
    def paintEvent(self, _):
        t = _now()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        come = ease((t - self.came_at) / .45, OUT) if self.shown else 1 - ease((t - self.came_at) / .3)
        p.setOpacity(max(0.0, min(1.0, come)))
        p.translate(0, (1 - come) * 16)
        box = QRectF(0, 0, self.width(), self.HEIGHT)
        solid(p, box, self.HEIGHT / 2)
        if self.state == "busy":
            self.border(p, box, t)
        self.hits = []
        fade = ease((t - self.change_at) / .3) if self.change_at > 0 else 1.0
        p.setOpacity(max(0.0, min(1.0, come)) * fade)
        getattr(self, "draw_" + self.state)(p, box, t)
        p.end()

    def border(self, p, box, t):
        gradient = QConicalGradient(box.center(), -t * 160 % 360)
        for i, name in enumerate(RAINBOW):
            gradient.setColorAt(i / (len(RAINBOW) - 1), QColor(name))
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(gradient, 2.4))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), self.HEIGHT / 2 - 1, self.HEIGHT / 2 - 1)
        p.restore()

    def ink(self):
        return QColor(T["fg"])

    def tone(self, alpha):
        """Полупрозрачная подложка цвета текста: тёмная в светлой теме, светлая в тёмной."""
        colour = QColor(T["fg"])
        colour.setAlpha(alpha)
        return colour

    def draw_choose(self, p, box, t):
        """Одна главная кнопка «Убрать» (акцент, искра) и крестик «снять выделение»."""
        goer = QRectF(8, 8, self.MANY if self.heavy else self.GO, 40)
        if self.heavy:
            p.setPen(self.ink())
            p.setFont(font(13, True))
            p.drawText(goer, Qt.AlignCenter, "Слишком много: выдели предмет поменьше")
            return self.draw_kill(p, goer)
        self.hits.append((goer, "go"))
        p.setPen(Qt.NoPen)
        lift = QColor(T["ac"])
        if self.hover == "go":
            lift = lift.lighter(108)
        p.setBrush(lift)
        p.drawRoundedRect(goer, 20, 20)
        sparkle(p, QPointF(goer.left() + 24, goer.center().y()), 18, T["on"])
        p.setPen(QColor(T["on"]))
        p.setFont(font(13, True))
        p.drawText(goer.adjusted(42, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft, "Убрать")
        self.draw_kill(p, goer)

    def draw_kill(self, p, goer):
        kill = QRectF(goer.right() + 6, 11, 34, 34)
        self.hits.append((kill, "clear"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(30 if self.hover == "clear" else 0))
        p.drawEllipse(kill)
        lens.draw(p, "close", kill.center(), 15, QColor(T["mu"]))

    def draw_busy(self, p, box, t):
        ink = self.ink()
        orb = QPointF(8 + 18 + 4, 28)
        p.save()
        p.translate(orb)
        p.rotate(t * 330 % 360)
        p.setPen(Qt.NoPen)
        p.setBrush(rainbow(0))
        p.drawEllipse(QPointF(0, 0), 13, 13)
        p.restore()
        p.setPen(ink)
        p.setFont(font(13, True))
        p.drawText(QRectF(54, 8, 150, 22), Qt.AlignVCenter | Qt.AlignLeft, self.caption or "Рисую заплатку")
        bar = QRectF(54, 36, 134, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(30))
        p.drawRoundedRect(bar, 2, 2)
        fill = QRectF(bar.left(), bar.top(), max(6.0, bar.width() * self.share), bar.height())
        line = QLinearGradient(bar.left(), 0, bar.right(), 0)
        for i, name in enumerate(RAINBOW[:-1]):
            line.setColorAt(i / (len(RAINBOW) - 2), QColor(name))
        p.setBrush(line)
        p.drawRoundedRect(fill, 2, 2)
        stop = QRectF(self.width() - 8 - 70, 10, 70, 36)
        self.hits.append((stop, "stop"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(28 if self.hover != "stop" else 45))
        p.drawRoundedRect(stop, 18, 18)
        p.setPen(ink)
        p.setFont(font(12, True))
        p.drawText(stop, Qt.AlignCenter, "Стоп")

    def draw_done(self, p, box, t):
        ink = self.ink()
        pop = ease((t - self.change_at) / .6, OUT) if self.change_at > 0 else 1.0
        centre = QPointF(8 + 18 + 4, 28)
        p.save()
        p.translate(centre)
        p.scale(max(.01, pop), max(.01, pop))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2f9e6b"))
        p.drawEllipse(QPointF(0, 0), 14, 14)
        p.restore()
        lens.draw(p, "check", centre, 16 * max(.01, pop), QColor("#ffffff"), 2.4)
        p.setPen(ink)
        p.setFont(font(13, True))
        p.drawText(QRectF(54, 8, 80, 40), Qt.AlignVCenter | Qt.AlignLeft, "Готово")
        if self.generative():
            more = QRectF(self.width() - 8 - 118 - 8 - 78, 10, 78, 36)
            self.hits.append((more, "again"))
            p.setPen(Qt.NoPen)
            p.setBrush(self.tone(28 if self.hover != "again" else 45))
            p.drawRoundedRect(more, 18, 18)
            lens.draw(p, "retry", QPointF(more.left() + 20, more.center().y()), 15, ink)
            p.setPen(ink)
            p.setFont(font(12, True))
            p.drawText(QRectF(more.left() + 34, more.top(), 44, 36), Qt.AlignVCenter | Qt.AlignLeft, "Ещё")
        back = QRectF(self.width() - 8 - 118, 10, 118, 36)
        self.hits.append((back, "revert"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(28 if self.hover != "revert" else 45))
        p.drawRoundedRect(back, 18, 18)
        lens.draw(p, "undo", QPointF(back.left() + 22, back.center().y()), 16, ink)
        p.setPen(ink)
        p.setFont(font(12, True))
        p.drawText(QRectF(back.left() + 38, back.top(), 78, 36), Qt.AlignVCenter | Qt.AlignLeft, "Вернуть")

    # --- мышь ---
    def where(self, point):
        for rect, key in self.hits:
            if rect.contains(point):
                return key
        return ""

    def mouseMoveEvent(self, event):
        key = self.where(event.position())
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        key = self.where(event.position())
        if key in ("rm", "bg", "sw"):
            self.pick(key)
        elif key == "again":
            self.again.emit()
        elif key == "model":
            chip = next((r for r, k in self.hits if k == "model"), QRectF())
            self.models.emit(QPointF(self.mapToGlobal(QPointF(chip.left(), chip.bottom() + 6).toPoint())))
        elif key == "go":
            self.go.emit()
        elif key == "stop":
            self.stop.emit()
        elif key == "clear":
            self.clear.emit()
        elif key == "revert":
            self.revert.emit()
        event.accept()


# --- связка с «Фоторедактором» ---------------------------------------------------------------
class Tools(QWidget):
    """Колонка с инструментами выделения: лассо, рамка, кисть, «вернуть» и «по слову».
    Под кистью и резинкой выезжает вертикальный ползунок размера."""
    chosen = Signal(str)
    sized = Signal(int)

    ITEMS = (("lasso", "Лассо"), ("rect", "Прямоугольник"), ("brush", "Кисть"),
             ("rubber", "Вернуть: стереть часть выделения"), ("word", "Выделить словами"))
    ICONS = {"lasso": "lasso", "rect": "marquee", "brush": "brush", "rubber": "rubber", "word": "text"}
    SLIDER = 96

    def __init__(self, parent):
        super().__init__(parent)
        self.tool, self.hover, self.hits, self.size = "lasso", "", [], 36
        self.track, self.drag = QRectF(), False
        self.setMouseTracking(True)
        self.fit()
        self.hide()

    def has_slider(self):
        return self.tool in ("brush", "rubber")

    def fit(self):
        self.setFixedSize(52, 8 + 44 * len(self.ITEMS) + 8 + (self.SLIDER + 14 if self.has_slider() else 0))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        solid(p, QRectF(0, 0, self.width(), self.height()), 26)
        self.hits = []
        for i, (key, tip) in enumerate(self.ITEMS):
            rect = QRectF(6, 8 + i * 44, 40, 40)
            self.hits.append((rect, key))
            on = key == self.tool
            p.setPen(Qt.NoPen)
            hover = QColor(T["fg"])
            hover.setAlpha(22 if self.hover == key else 0)
            p.setBrush(QColor(T["ac"]) if on else hover)
            p.drawEllipse(rect)
            lens.draw(p, self.ICONS[key], rect.center(), 21, QColor(T["on"] if on else T["fg"]))
        if self.has_slider():
            top = 8 + 44 * len(self.ITEMS) + 6
            self.track = QRectF(18, top, 16, self.SLIDER)
            mid = self.track.center().x()
            groove = QColor(T["fg"])
            groove.setAlpha(40)
            p.setPen(QPen(groove, 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(mid, self.track.top() + 6), QPointF(mid, self.track.bottom() - 6))
            share = (self.size - 10) / 110
            y = self.track.bottom() - 6 - share * (self.SLIDER - 12)
            p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(mid, self.track.bottom() - 6), QPointF(mid, y))
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(QColor(T["card"]))
            p.drawEllipse(QPointF(mid, y), 7, 7)
        p.end()

    def set_size(self, size, tell=True):
        self.size = max(10, min(120, int(size)))
        self.update()
        if tell:
            self.sized.emit(self.size)

    def slide(self, y):
        share = 1 - (y - self.track.top() - 6) / max(1.0, self.SLIDER - 12)
        self.set_size(10 + 110 * max(0.0, min(1.0, share)))

    def mouseMoveEvent(self, event):
        if self.drag:
            return self.slide(event.position().y())
        key = next((k for r, k in self.hits if r.contains(event.position())), "")
        if key != self.hover:
            self.hover = key
            self.setToolTip(dict(self.ITEMS).get(key, ""))
            self.update()

    def mouseReleaseEvent(self, _):
        self.drag = False

    def leaveEvent(self, _):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        if self.has_slider() and self.track.adjusted(-8, 0, 8, 0).contains(event.position()):
            self.drag = True
            self.slide(event.position().y())
        for rect, key in self.hits:
            if rect.contains(event.position()):
                if key != "word":
                    self.tool = key
                    self.fit()
                self.chosen.emit(key)
                self.update()
        event.accept()


class GenFill(QObject):
    """Режим «Убрать объект» внутри PhotoEdit: слой, остров, инструменты и нейросеть в фоне."""

    def __init__(self, editor):
        super().__init__(editor)
        from .toolbox import Work
        self.editor = editor
        self.layer = FillLayer(editor.view)
        self.island = Island(editor)
        self.tools = Tools(editor)
        self.work = Work(self)
        self.on = False
        self.undo = None          # (индекс, прежний путь, его настройки кадра)
        self.layer.selected.connect(self.selected)
        self.layer.finished.connect(self.landed)
        self.island.go.connect(self.start)
        self.island.stop.connect(self.cancel)
        self.island.clear.connect(self.layer.clear)
        self.island.revert.connect(self.revert)
        self.island.again.connect(self.again)
        self.island.picked.connect(lambda _: self.label())
        self.last = None          # (выделение PIL, описание, режим) для кнопки «Ещё»
        self.island.soon.connect(lambda text: editor.box.say(text))
        self.island.models.connect(self.model_menu)
        self.tools.chosen.connect(self.choose_tool)
        self.tools.sized.connect(self.set_brush)
        self.layer.sized.connect(lambda size: self.tools.set_size(size, False))
        self.work.progress.connect(self.progress)
        self.work.finished.connect(self.finished)

    # --- вход и выход ---
    def blocked(self):
        e = self.editor
        if not e.paths or e.small is None:
            return "Сначала открой фото"
        if photo_framed(e):
            return "«Убрать объект» работает на целом кадре: сбрось поворот, наклон и обрезку"
        problem = toolwork.unsupported()
        return ("Здесь не получится: нужна macOS 14 или новее" if problem else "")

    def toggle(self):
        if self.on:
            return self.leave()
        problem = self.blocked()
        if problem:
            return self.editor.box.say(problem)
        self.on = True
        self.label()
        self.layer.open(self.editor.small.size)
        self.tools.show()
        self.tools.raise_()
        self.editor.arrange()
        self.editor.box.say("Выдели область: лассо, рамка или кисть")

    def leave(self):
        if self.work.running:
            self.work.cancel()
        self.on = False
        self.layer.close_layer()
        self.island.show_island(False)
        self.tools.hide()
        self.island.settle("choose", True)
        self.editor.arrange()

    def arrange(self):
        """Вызывается из arrange() страницы: ставим остров и инструменты по размеру фото."""
        e = self.editor
        area = e.photo_area()
        if self.on:
            self.layer.setGeometry(e.view.rect())
            self.tools.move(area.left() + 12, area.center().y() - self.tools.height() // 2)
            self.tools.raise_()
        self.island.anchor(area.center().x(), area.bottom() - 16)
        if self.island.isVisible():
            self.island.raise_()

    def store(self):
        from .llm import store as model_store
        return model_store.Store(self.editor.box.host.settings.get("llm_folder") or None)

    def model_menu(self, where):
        """Модель заливки одна: LaMa убирает выделенное и дорисовывает фон."""
        from PySide6.QtWidgets import QMenu
        from .neural import inpaint
        menu = QMenu(self.editor)
        lama = menu.addAction("Убрать объект" + ("" if inpaint.ready() else " (нейросеть скачается при первом запуске)"))
        lama.setEnabled(False)
        menu.exec(where.toPoint())

    def label(self):
        """Модель в интерфейсе не называем: человеку важен результат, а не имя нейросети."""
        self.island.update()

    def choose_tool(self, key):
        """Лассо, рамка, кисть и «вернуть» ставятся в слой; «по слову» спрашивает, что искать."""
        if key == "word":
            return self.ask_words()
        self.layer.rubber = key == "rubber"
        self.layer.tool = "brush" if key == "rubber" else key
        self.layer.update()
        self.arrange()

    def set_brush(self, size):
        self.layer.size = size
        self.layer.update()

    def ask_words(self):
        text, ok = sheet.text(self.editor, "Выделить словами", "Что выделить на фото?")
        if ok and text.strip():
            self.select_words(text.strip())

    def select_words(self, what):
        """Выделить названное словами (CLIPSeg ищет, заливка потом убирает)."""
        from .neural import findobject
        from .toolbox import Work
        words = findobject.english(what)
        if not words or not self.on:
            return self.editor.box.say("Не понял, что выделить: обведи сам")
        if getattr(self, "finder", None) is None:
            self.finder = Work(self)
            self.finder.finished.connect(self.found)
        picture = self.editor.small

        def job(progress, cancelled):
            if not findobject.ready():
                findobject.prepare(progress, cancelled)
            return findobject.find(picture, words)

        self.editor.box.say("Ищу на фото: " + what)
        self.finder.start(job)

    def found(self, mask, error, stopped):
        if error or stopped:
            return self.editor.box.say("Не получилось найти: " + (error or "остановлено"))
        if mask is None:
            return self.editor.box.say("Такого на фото не нашёл: обведи сам")
        if self.on and self.layer.mask is not None:
            self.layer.set_mask(mask)

    def reset(self):
        """Открыли другое фото: прежнее выделение не подходит."""
        if self.on:
            self.layer.open(self.editor.small.size)
            self.island.show_island(False)
            self.island.settle("choose", True)

    # --- ход ---
    def selected(self, has):
        if self.work.running:
            return
        self.island.heavy = has and self.layer.heavy
        if has:
            self.island.settle("choose", True)
        self.island.show_island(has)
        self.arrange()

    def start(self):
        if self.work.running or not self.layer.has():
            return
        e = self.editor
        if self.layer.heavy:
            return e.box.say(inpaint.HEAVY.capitalize())
        index = e.index
        path = e.paths[index]
        source = e.erased.get(path, path)
        try:
            picture = toolwork.load_picture(source)[0]
        except Exception as problem:
            return e.box.say(str(problem).capitalize())
        if picture.mode == "RGBA" and picture.getchannel("A").getextrema()[0] == 255:
            picture = picture.convert("RGB")
        selection = self.layer.full_mask(picture.size)
        self.job_for = (index, path)
        mode = self.island.preset
        words = self.island.prompt.text().strip()
        job = self.erase_job(picture, selection)
        self.last = (selection, words, mode)
        self.island.share, self.island.caption = 0.0, "Готовлюсь"
        self.island.settle("busy")
        self.layer.begin()
        self.work.start(job)
        e.box.busy.emit()

    def erase_job(self, picture, selection):
        def job(progress, cancelled):
            inpaint.prepare(progress, cancelled)
            progress(0.0, "Дорисовываю фон")
            return inpaint.erase(picture, selection, progress, cancelled)
        return job

    def again(self):
        """«Ещё»: возвращаем прежнее фото, выделение на месте, рисуем другим вариантом."""
        if self.work.running or not self.last or not self.undo:
            return
        selection, words, mode = self.last
        self.revert()
        self.layer.set_mask(selection)
        self.island.preset = mode
        self.island.prompt.setText(words)
        self.island.settle("choose", True)
        self.label()
        self.start()

    def progress(self, share, caption):
        self.island.share = share
        self.island.caption = caption if len(caption) < 24 else caption[:23] + "…"

    def cancel(self):
        if self.work.running:
            self.work.cancel()

    def finished(self, result, error, stopped):
        self.editor.box.busy.emit()
        if error or stopped or result is None:
            self.layer.abort()
            self.island.settle("choose")
            self.island.show_island(self.layer.has())
            if error:
                stats.track("tool.fail")
                self.editor.box.say("Не получилось: " + error)
            return
        self.layer.reveal(result, result)

    def landed(self, picture):
        """Заплатка проявилась: кладём её в фото, остров показывает «Готово»."""
        e = self.editor
        index, path = self.job_for
        if index >= len(e.paths) or e.paths[index] != path:
            return self.layer.clear()
        prior = dict(e.frames.get(path, {}))
        e.swap_picture(index, picture)
        self.undo = (index, path, prior)
        self.layer.clear_quiet()
        self.island.settle("done")
        self.island.show_island(True)
        stats.track("tool.eraser" if self.last is None or self.last[2] == "rm" else "tool.genfill")

    def revert(self):
        if not self.undo:
            return
        index, path, prior = self.undo
        e = self.editor
        if index < len(e.paths):
            now = e.paths[index]
            e.frames[path] = e.frames.pop(now, prior)
            e.paths[index] = path
            e.outputs = []
            e.show_at(index, keep=False)
            e.refresh()
        self.undo = None
        self.island.show_island(False)
        self.island.settle("choose", True)
        self.layer.open(e.small.size)


def photo_framed(editor):
    from . import photo
    return photo.framed(editor.look)
