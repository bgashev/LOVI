"""Лёгкая тень вокруг безрамочного окна.

Окно целиком занято содержимым, поэтому тень — отдельное прозрачное окно-кольцо. Оно «принадлежит»
главному (с ним сворачивается, не вылезает поверх чужих окон), пропускает мышь и клавиши, а под
самим окном ничего не рисует, так что ничего не перекрывает и не обрезает."""
import sys

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .widgets import WINDOW, is_full

REACH = 18      # насколько тень выходит за окно, px
DEPTH = 3       # и насколько сдвинута вниз: свет сверху
STRENGTH = 46   # самая тёмная точка у края, из 255
TOOL = 78       # то же у отдельных окон инструментов: они лежат поверх программы того же цвета


class Halo(QWidget):
    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
                         | Qt.WindowTransparentForInput | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.owner, self.cache, self.cache_key = owner, None, None

    def rim(self):
        """Цвет каймы, если углы окна обрезаны маской (frame.corner_way), иначе None."""
        colour = getattr(self.owner, "corner_rim", None)
        return colour and colour()

    def plate(self, width, height):
        """Готовая картинка кольца: слоями от самого прозрачного к самому тёмному."""
        key = (width, height)
        if self.cache_key == key:
            return self.cache
        image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        inner = QRectF(REACH, REACH + DEPTH, width - 2 * REACH, height - 2 * REACH - DEPTH)
        radius = self.owner.corner_radius if self.rim() else WINDOW["radius"]
        steps, strength = REACH, TOOL if hasattr(self.owner, "corner_way") else STRENGTH
        for i in range(steps):
            grow = REACH - i               # от дальнего слоя к ближнему
            share = (1 - grow / REACH) ** 2.2
            colour = QColor(0, 0, 0, max(1, int(strength * share / 3.2)))
            p.setPen(QPen(colour, 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(inner.adjusted(-grow, -grow, grow, grow), radius + grow, radius + grow)
        # под самим окном — чисто: сюда тень не заходит
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        hole = QPainterPath()
        hole.addRoundedRect(QRectF(REACH, REACH, width - 2 * REACH, height - 2 * REACH - DEPTH),
                            radius, radius)
        p.fillPath(hole, Qt.transparent)
        p.end()
        self.cache, self.cache_key = image, key
        return image

    def nine(self, p):
        """Кольцо рисуем один раз маленьким и растягиваем: углы как есть, стороны тянутся. Пока окно тянут за край,
        заново его не считаем."""
        w, h = self.width(), self.height()
        c = REACH * 2 + DEPTH + max(self.owner.corner_radius if self.rim() else 0, WINDOW["radius"]) + 4
        side = 2 * c + 8
        if w < side or h < side:
            return p.drawImage(0, 0, self.plate(w, h))
        art = self.plate(side, side)
        for x, wide, sx, sw in ((0, c, 0, c), (c, w - 2 * c, c, 8), (w - c, c, c + 8, c)):
            for y, high, sy, sh in ((0, c, 0, c), (c, h - 2 * c, c, 8), (h - c, c, c + 8, c)):
                if (sw, sh) != (8, 8):          # середина пустая
                    p.drawImage(QRect(x, y, wide, high), art, QRect(sx, sy, sw, sh))

    def paintEvent(self, _):
        p = QPainter(self)
        self.nine(p)
        rim = self.rim()
        if rim and not is_full(self.owner):     # гладкий край поверх зубцов маски
            from .frame import rim_shape
            p.setRenderHint(QPainter.Antialiasing)
            box = QRectF(self.rect()).adjusted(REACH, REACH, -REACH, -REACH - DEPTH)
            p.fillPath(rim_shape(box, self.owner.corner_radius), QColor(rim))
        if getattr(self.owner, "corner_way", "smooth") != "smooth" and not is_full(self.owner):
            from .frame import KANT, kant       # внутри окна видео или страница: кромка ложится снаружи
            half = KANT / 2
            box = QRectF(self.rect()).adjusted(REACH - half, REACH - half, half - REACH, half - REACH - DEPTH)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(Qt.NoBrush)
            p.setPen(kant())
            p.drawRoundedRect(box, self.owner.corner_radius + half, self.owner.corner_radius + half)
        p.end()

    def follow(self):
        owner = self.owner
        full = owner.isMaximized() or owner.isFullScreen() or owner.isMinimized()
        if not owner.isVisible() or full or getattr(owner, "zoom", None) or getattr(owner, "sizing", False):
            return self.hide()       # пока окно летит, под ним играет снимок: тень была бы сама по себе
        frame = owner.frameGeometry()
        self.setGeometry(frame.adjusted(-REACH, -REACH, REACH, REACH + DEPTH))
        if not self.isVisible():
            self.show()


class Follower(QObject):
    """Следит за окном и подгоняет тень: ход, размер, показ, сворачивание, разворот."""
    WATCH = {QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide, QEvent.WindowStateChange,
             QEvent.Close}

    def __init__(self, owner, halo):
        super().__init__(owner)
        self.halo, self.pending = halo, False
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(0)
        self.later.timeout.connect(halo.follow)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in self.WATCH:
            if kind == QEvent.Close:
                self.halo.hide()
            else:
                if kind == QEvent.Move and self.halo.isVisible() and self.halo.rim():
                    # кайма — часть края окна, ей отставать нельзя
                    self.halo.move(watched.frameGeometry().topLeft() - QPoint(REACH, REACH))
                self.later.start()   # один пересчёт за цикл, а не на каждое событие
        return False


def attach(window):
    """Повесить тень на окно. Только Windows и macOS; на других системах рамка своя."""
    if sys.platform not in ("win32", "darwin"):
        return None
    halo = Halo(window)
    window.installEventFilter(Follower(window, halo))
    window.halo = halo
    return halo
