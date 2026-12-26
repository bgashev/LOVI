"""Общее для «картиночных» инструментов: просмотр до/после шторкой, карточки выбора, лента."""
import os

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from .studio import card, rounded, text
from .toolparts import painter
from .widgets import T


def qimage(picture):
    """PIL-картинка → QImage (своя копия байтов)."""
    rgba = picture.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    return QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format_RGBA8888).copy()


def checker(size=12):
    tile = QPixmap(size * 2, size * 2)
    light = QColor(T["bg"]).lightness() > 128
    tile.fill(QColor("#EDEAE5" if light else "#26231F"))
    p = QPainter(tile)
    other = QColor("#DBD6CF" if light else "#33302B")
    p.fillRect(0, 0, size, size, other)
    p.fillRect(size, size, size, size, other)
    p.end()
    return tile


class CompareView(QWidget):
    """Картинка с зумом и перемещением; если есть «после», между ними ездит шторка.

    Обе картинки кладутся в один и тот же прямоугольник, даже если разных размеров:
    так видно честную разницу в деталях."""
    zoomed = Signal(float)
    bare = False      # без плашки: снимок лежит прямо на странице
    veiled = False    # картинку сейчас показывают «Слои»

    def __init__(self, parent=None, labels=("ДО", "ПОСЛЕ")):
        super().__init__(parent)
        self.before = self.after = self.svg = None
        self.labels = labels
        self.scale, self.center = 0.0, QPointF(.5, .5)  # 0 — «вписать целиком»
        self.split, self.drag, self.last = .5, None, None
        self.hold = False  # пока держат кнопку «оригинал»
        self.message = ""
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)

    def set_images(self, before, after=None, svg=None, keep=False):
        self.before, self.after, self.svg = before, after, svg
        if not keep:
            self.scale, self.center, self.split = 0.0, QPointF(.5, .5), .5
        self.update()

    def comparing(self):
        return self.before is not None and (self.after is not None or self.svg is not None)

    def fitted(self):
        if self.before is None:
            return 1.0
        pad = 2 if self.bare else 24
        return min((self.width() - pad) / self.before.width(),
                   (self.height() - pad) / self.before.height(), 4.0)

    def zoom_now(self):
        return self.scale or self.fitted()

    def target(self):
        s = self.zoom_now()
        wide, high = self.before.width() * s, self.before.height() * s
        return QRectF(self.width() / 2 - self.center.x() * wide,
                      self.height() / 2 - self.center.y() * high, wide, high)

    def zoom(self, factor, at=None):
        if self.before is None:
            return
        at = at or QPointF(self.width() / 2, self.height() / 2)
        old = self.target()
        share = QPointF((at.x() - old.x()) / old.width(), (at.y() - old.y()) / old.height())
        scale = max(self.fitted(), min(max(8.0, self.fitted() * 16), self.zoom_now() * factor))
        wide, high = self.before.width() * scale, self.before.height() * scale
        self.scale = scale
        self.center = QPointF(share.x() + (self.width() / 2 - at.x()) / wide,
                              share.y() + (self.height() / 2 - at.y()) / high)
        if scale <= self.fitted() * 1.001:
            self.fit()
        self.clamp()
        self.zoomed.emit(scale)
        self.update()

    def clamp(self):
        self.center = QPointF(max(0.0, min(1.0, self.center.x())),
                              max(0.0, min(1.0, self.center.y())))

    def fit(self):
        self.scale, self.center = 0.0, QPointF(.5, .5)
        self.update()

    def visible_part(self):
        """Какая доля картинки сейчас на экране: (x0, y0, x1, y1) от 0 до 1."""
        box = self.target()
        return (max(0.0, -box.x() / box.width()), max(0.0, -box.y() / box.height()),
                min(1.0, (self.width() - box.x()) / box.width()),
                min(1.0, (self.height() - box.y()) / box.height()))

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if steps:
            self.zoom(1.25 ** steps, event.position())

    def split_x(self):
        return self.width() * self.split

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.before is None:
            return
        if self.comparing() and abs(event.position().x() - self.split_x()) < 28:
            self.drag = "split"
        else:
            self.drag, self.last = "pan", event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if self.drag == "split":
            self.split = max(.02, min(.98, x / self.width()))
            self.update()
        elif self.drag == "pan":
            box = self.target()
            moved = event.position() - self.last
            self.last = event.position()
            self.scale = self.zoom_now()
            self.center -= QPointF(moved.x() / box.width(), moved.y() / box.height())
            self.clamp()
            self.update()
        else:
            near = self.comparing() and abs(x - self.split_x()) < 28
            self.setCursor(Qt.SizeHorCursor if near else Qt.OpenHandCursor)

    def mouseReleaseEvent(self, _):
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        if self.scale:
            self.fit()
        else:
            self.zoom(max(2.0, 1 / max(self.fitted(), .01)), event.position())

    def tag(self, p, label, left):
        p.setFont(p.font())
        wide = 22 + 8 * len(label)
        box = QRectF(12 if left else self.width() - wide - 12, 12, wide, 26)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 16, 190))
        p.drawRoundedRect(box, 13, 13)
        text(p, box, label, 11, "#FFFFFF", 800)

    def paintEvent(self, _):
        if self.veiled:
            return
        p = painter(self)
        if self.bare and self.before is not None:
            p.setClipPath(rounded(self.target().intersected(QRectF(self.rect())), 18))
        else:
            card(p, self.rect(), 22)
            p.setClipPath(rounded(self.rect().adjusted(1, 1, -1, -1), 21))
        if self.before is None:
            text(p, QRectF(self.rect()), self.message, 13, T["mu"], 600)
            return
        box = self.target()
        p.save()
        p.setClipRect(box, Qt.IntersectClip)
        p.drawTiledPixmap(box, checker(), box.topLeft() * -1)
        p.restore()
        # крупный план рисуем без сглаживания: видны настоящие пиксели
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom_now() < 3)
        if not self.comparing() or self.hold:
            p.drawImage(box, self.before)
        else:
            cut = self.split_x()
            for part, after in ((QRectF(0, 0, cut, self.height()), False),
                                (QRectF(cut, 0, self.width() - cut, self.height()), True)):
                p.save()
                p.setClipRect(part, Qt.IntersectClip)
                if not after:
                    p.drawImage(box, self.before)
                elif self.svg is not None:
                    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                    self.svg.render(p, box)
                else:
                    ratio = self.after.width() / max(1, self.before.width())
                    p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom_now() < 3 * ratio)
                    p.drawImage(box, self.after)
                p.restore()
            p.setPen(QPen(QColor(255, 255, 255, 230), 2))
            p.drawLine(QPointF(cut, 0), QPointF(cut, self.height()))
            mid = QPointF(cut, self.height() / 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(mid, 22, 22)
            p.setPen(QPen(QColor(T["on"]), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            for sign in (-1, 1):
                tip = mid + QPointF(sign * 11, 0)
                p.drawLine(tip, tip + QPointF(-sign * 5, -5))
                p.drawLine(tip, tip + QPointF(-sign * 5, 5))
            self.tag(p, self.labels[0], True)
            self.tag(p, self.labels[1], False)


class Choice(QAbstractButton):
    """Крупная карточка выбора: значок, название, пояснение и пометка справа."""
    MARKS = {"photo": "photo", "fast": "bolt", "art": "brush"}

    def __init__(self, parent, key, title, note, clicked):
        super().__init__(parent)
        self.key, self.title, self.note, self.mark = key, title, note, ""
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(title)
        self.clicked.connect(lambda: clicked(key))

    def paintEvent(self, _):
        from .screenrec.tiles import icon
        from .voiceparts import pick
        p = painter(self)
        on = self.isChecked()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(T["soft"] if self.underMouse() and not on else T["bg"]))
        p.setPen(pick(1.5) if on else Qt.NoPen)
        p.drawRoundedRect(box, 16, 16)
        align = Qt.AlignLeft | Qt.AlignVCenter
        two = self.height() >= 48
        side = min(36, self.height() - 8)
        spot = QRectF(10, (self.height() - side) / 2, side, side)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"] if on else T["card"]))
        p.drawRoundedRect(spot, 11, 11)
        icon(p, self.MARKS.get(self.key, "spark"), spot.center(), "#FFFFFF" if on else T["fg"],
             side * .55)
        left = spot.right() + 10
        wide = self.width() - left - 10
        ready = self.mark.startswith("✓")
        extra = 20 if ready else 52 if self.mark else 0
        text(p, QRectF(left, 8 if two else 0, wide - extra, 20 if two else self.height()),
             self.title, 12, None, 800, align=align, elide=True)
        if two:
            text(p, QRectF(left, self.height() - 26, wide, 18), self.note, 10, T["mu"], 500,
                 align=align, elide=True)
        where = QRectF(self.width() - 66, 8 if two else 0, 54, 20 if two else self.height())
        if ready:  # скачана: зелёная точка вместо слова
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(QPointF(where.right() - 4, where.center().y()), 4, 4)
        elif self.mark:
            text(p, where, self.mark, 10, T["mu"], 800, align=Qt.AlignRight | Qt.AlignVCenter)


class Strip(QWidget):
    """Лента файлов пачки: миниатюра, состояние, щелчок открывает, крестик убирает."""
    picked = Signal(int)
    removed = Signal(int)
    more = Signal()
    STEP = 76

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items, self.current, self.offset = [], 0, 0
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    def set_items(self, items, current):
        """items: [{"path", "thumb": QImage, "state": ""|"done"|"work"|"fail"}]"""
        self.items, self.current = items, current
        room = max(1, (self.width() - self.STEP) // self.STEP)
        self.offset = max(0, min(self.offset, max(0, len(items) - room)))
        if current < self.offset:
            self.offset = current
        elif current >= self.offset + room:
            self.offset = current - room + 1
        self.update()

    def cells(self):
        x = 0
        for i in range(self.offset, len(self.items)):
            if x + self.STEP * 2 > self.width():
                break
            yield i, QRect(x, 4, 68, 56)
            x += self.STEP

    def plus(self):
        shown = len(list(self.cells()))
        return QRect(shown * self.STEP, 4, 68, 56)

    def wheelEvent(self, event):
        step = -1 if event.angleDelta().y() > 0 else 1
        self.offset = max(0, min(len(self.items) - 1, self.offset + step))
        self.update()

    def mouseMoveEvent(self, event):
        at = event.position().toPoint()
        tip = next((os.path.basename(self.items[i]["path"]) for i, box in self.cells()
                    if box.contains(at)), "Добавить картинки" if self.plus().contains(at) else "")
        self.setToolTip(tip)

    def mousePressEvent(self, event):
        at = event.position().toPoint()
        if self.plus().contains(at):
            return self.more.emit()
        for i, box in self.cells():
            if box.contains(at):
                cross = QRect(box.right() - 22, box.top(), 22, 22)
                return self.removed.emit(i) if cross.contains(at) else self.picked.emit(i)

    def paintEvent(self, _):
        p = painter(self)
        for i, box in self.cells():
            item = self.items[i]
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(box), 12, 12)
            p.save()
            p.setClipPath(shape)
            p.fillRect(box, QColor(T["soft"]))
            thumb = item.get("thumb")
            if thumb:
                s = max(box.width() / thumb.width(), box.height() / thumb.height())
                wide, high = thumb.width() * s, thumb.height() * s
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(QRectF(box.center().x() - wide / 2, box.center().y() - high / 2,
                                   wide, high), thumb)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"] if i == self.current else T["line"]),
                          2.4 if i == self.current else 1))
            p.drawPath(shape)
            badge = {"done": ("✓", T["ok"]), "fail": ("!", T["bad"]), "work": ("…", T["ac"])}.get(
                item.get("state"))
            if badge:
                spot = QRectF(box.left() + 4, box.bottom() - 21, 18, 18)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(badge[1]))
                p.drawEllipse(spot)
                text(p, spot, badge[0], 11, "#FFFFFF", 900)
            spot = QRectF(box.right() - 20, box.top() + 2, 18, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 18, 16, 170))
            p.drawEllipse(spot)
            text(p, spot, "✕", 10, "#FFFFFF", 700)
        if self.items:
            box = self.plus()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["line"]), 1.6, Qt.DashLine))
            p.drawRoundedRect(QRectF(box), 12, 12)
            text(p, QRectF(box), "+", 22, T["mu"], 600)
