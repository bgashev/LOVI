"""Нижняя полка и маячок «Меня видно» на экране LOVI Drop — вариант «B · Полка».

Маячок: стеклянная капсула с круглым значком; включён — акцент, антенна и расходящееся
кольцо, выключен — серый перечёркнутый глаз. При наведении капсула раскрывается влево
и подписывает, что значит каждое состояние.

Полка: одна стеклянная подложка внизу. На ней карточки файлов с цветной плиткой типа,
счётчик «+N», разделитель и круглая кнопка «+». Карточки въезжают с лёгким пружинящим
увеличением и уходят, уменьшаясь; крестик выезжает только при наведении.

Оба виджета сами ничего не крутят: экран LOVI Drop зовёт step() на каждом своём кадре."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import dropclip
from .llm.lens import draw, slab
from .parts import font
from .widgets import T


def colour(name, alpha=1.0):
    c = QColor(T[name] if name in T else name)
    c.setAlphaF(alpha)
    return c


def weighted(size, weight):
    item = font(size)
    item.setWeight(weight)
    return item


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def spring(t):
    """Выход с небольшим перелётом, как cubic-bezier(.34,1.56,.64,1) в превью."""
    t = min(1.0, max(0.0, t))
    c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def toward(value, goal, dt, span):
    step = dt / span
    return min(goal, value + step) if goal > value else max(goal, value - step)


def antenna(p, centre, size, pen):
    """Две дуги над точкой: «тебя слышно рядом»."""
    p.save()
    p.translate(centre.x() - size / 2, centre.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for r in (10, 5):
        p.drawArc(QRectF(12 - r, 19.5 - r, 2 * r, 2 * r), 135 * 16, -90 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(pen.color())
    p.drawEllipse(QPointF(12, 19), 1.6, 1.6)
    p.restore()


def eye_off(p, centre, size, pen):
    p.save()
    p.translate(centre.x() - size / 2, centre.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    eye = QPainterPath(QPointF(3, 12))
    eye.quadTo(12, 3.5, 21, 12)
    eye.quadTo(12, 20.5, 3, 12)
    p.drawPath(eye)
    p.drawEllipse(QPointF(12, 12), 2.8, 2.8)
    p.drawLine(QPointF(4.5, 4.5), QPointF(19.5, 19.5))
    p.restore()


def cross(p, centre, half, pen):
    p.setPen(pen)
    p.drawLine(centre + QPointF(-half, -half), centre + QPointF(half, half))
    p.drawLine(centre + QPointF(half, -half), centre + QPointF(-half, half))


class Beacon(QAbstractButton):
    """«Меня видно»: капсула 42 высотой; вокруг поле PAD под расходящееся кольцо."""
    PAD, HIGH, DOT = 12, 42, 34
    WORDS = {True: ("Виден всегда", "пока LOVI запущена"),
             False: ("Только пока открыт", "когда закроешь, пропадёшь")}

    def __init__(self, parent):
        super().__init__(parent)
        self.on, self.open, self.last = True, 0.0, time.monotonic()
        self.hover, self.hint_until = False, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self.setFixedSize(self.HIGH + 2 * self.PAD, self.HIGH + 2 * self.PAD)
        self.clicked.connect(self.flipped)

    pad = PAD  # make_room и arrange ставят по видимой капсуле, а не по полю вокруг

    def sync(self, on):
        if on != self.on:
            self.on = on
            self.update()
        state = "всегда" if on else "только пока открыт LOVI Drop"
        self.setAccessibleName(f"Меня видно соседям: {state}")

    def flipped(self):
        self.hint_until = time.monotonic() + 1.8  # после щелчка показать, что теперь

    def label(self):
        title, note = self.WORDS[self.on]
        return (max(QFontMetrics(weighted(13, QFont.Bold)).horizontalAdvance(title),
                    QFontMetrics(weighted(11, QFont.Normal)).horizontalAdvance(note)) + 26)

    def capsule(self):
        return QRectF(self.PAD, self.PAD, self.width() - 2 * self.PAD, self.HIGH)

    def hitButton(self, pos):
        return self.capsule().contains(QPointF(pos))

    def mouseMoveEvent(self, event):
        self.hover = self.capsule().contains(event.position())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover = False
        super().leaveEvent(event)

    def step(self, now):
        dt, self.last = min(.05, now - self.last), now
        goal = 1.0 if (self.hover or self.hasFocus() or now < self.hint_until) else 0.0
        self.open = toward(self.open, goal, dt, .45)
        wide = round(self.HIGH + 2 * self.PAD + ease(self.open) * self.label())
        if wide != self.width():
            right = self.x() + self.width()
            self.setFixedWidth(wide)
            self.move(right - wide, self.y())  # растёт влево: правый край стоит
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = self.capsule()
        slab(p, box, self.HIGH / 2)
        centre = QPointF(box.right() - self.HIGH / 2, box.center().y())
        r = self.DOT / 2
        if self.on:
            k = (time.monotonic() % 2.4) / 2.4  # кольцо расходится и гаснет
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour("ac", .7 * (1 - k)), 1.5))
            ring = (r + 4) * (.8 + .7 * k)
            p.drawEllipse(centre, ring, ring)
            p.setPen(Qt.NoPen)
            p.setBrush(colour("ac"))
            p.drawEllipse(centre, r, r)
            antenna(p, centre, 18, QPen(colour("on"), 2, Qt.SolidLine, Qt.RoundCap))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(colour("soft"))
            p.drawEllipse(centre, r, r)
            eye_off(p, centre, 18, QPen(colour("mu"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.open > .02:
            shown = ease(self.open)
            text = QRectF(box.left() + 14, box.top(), centre.x() - r - 10 - box.left() - 14, box.height())
            p.save()
            p.setClipRect(text)
            p.setOpacity(shown)
            title, note = self.WORDS[self.on]
            p.setPen(colour("fg"))
            p.setFont(weighted(13, QFont.Bold))
            p.drawText(QRectF(text.left(), text.top() + 4, 400, 18), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setPen(colour("mu"))
            p.setFont(weighted(11, QFont.Normal))
            p.drawText(QRectF(text.left(), text.top() + 21, 400, 16), Qt.AlignLeft | Qt.AlignVCenter, note)
            p.restore()
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour("ac", .6), 1.5))
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), self.HIGH / 2 + 2, self.HIGH / 2 + 2)


# цвет плитки по типу файла
KINDS = (
    ("#E5484D", ("pdf",)),
    ("#3E63DD", ("doc", "docx", "rtf", "txt", "md", "odt", "pages")),
    ("#30A46C", ("xls", "xlsx", "csv", "ods", "numbers")),
    ("#F76B15", ("ppt", "pptx", "key", "odp")),
    ("#8E4EC6", ("png", "jpg", "jpeg", "gif", "webp", "heic", "svg", "bmp", "tif", "tiff", "psd")),
    ("#D6409F", ("mp4", "mov", "avi", "mkv", "webm", "m4v")),
    ("#12A594", ("mp3", "wav", "flac", "m4a", "ogg", "aac")),
    ("#A18072", ("zip", "rar", "7z", "tar", "gz")),
    ("#0090FF", ("py", "js", "ts", "html", "css", "json", "xml", "yml", "yaml")),
)


def tile_of(path):
    kind = dropclip.kind_of(path)
    if kind != "file":  # ссылка и текст: значок вместо расширения
        return "", QColor(dropclip.LINK_COLOUR if kind == "link" else dropclip.TEXT_COLOUR)
    if os.path.isdir(path):
        return "", QColor("#F5A623")
    ext = os.path.splitext(path)[1][1:].lower()
    for hex_, group in KINDS:
        if ext in group:
            return ext[:4].upper(), QColor(hex_)
    label = ext[:4].upper() or "ФАЙЛ"
    return label[:4], QColor.fromHsv(sum(map(ord, label)) * 37 % 360, 150, 180)


class Chip:
    def __init__(self, path):
        self.path, self.name = path, dropclip.title(path)
        self.kind = "folder" if os.path.isdir(path) else dropclip.kind_of(path)
        self.life, self.leaving, self.cross = 0.0, False, 0.0
        self.ext, self.tint = tile_of(path)


class Shelf(QWidget):
    """Стеклянная полка внизу: файлы, «+N», разделитель, круглая «+»."""
    removed = Signal(str)
    adding = Signal()
    PAD, GAP, HIGH, ADD, NAME = 6, 6, 40, 40, 140
    EDGE = 10  # поле вокруг подложки под тень и пружинку

    def __init__(self, parent):
        super().__init__(parent)
        self.items, self.more, self.extra = [], 0, []
        self.hot, self.add_hover, self.last = None, 0.0, time.monotonic()
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName("Файлы для отправки")

    def sync(self, files):
        shown = list(files[-3:])
        for item in self.items:
            if item.path in shown:
                item.leaving = False
            else:
                item.leaving = True
        known = {i.path for i in self.items}
        self.items += [Chip(path) for path in shown if path not in known]
        self.more = max(0, len(files) - 3)
        self.extra = [os.path.basename(f) for f in files[:-3]]
        self.relayout()

    # --- размеры ---
    def name_font(self):
        return weighted(13, QFont.DemiBold)

    def full(self, item):
        name = min(self.NAME, QFontMetrics(self.name_font()).horizontalAdvance(item.name))
        return 5 + 30 + 8 + name + 12 + 20 * ease(item.cross)

    def share(self, item):
        return ease(item.life)

    def parts(self):
        """Куски полки слева направо: (вид, ширина, предмет)."""
        out = []
        live = [i for i in self.items if self.share(i) > .001]
        for item in live:
            out.append(("chip", self.full(item) * self.share(item), item))
        if self.more:
            text = f"+{self.more}"
            out.append(("more", QFontMetrics(weighted(12, QFont.DemiBold)).horizontalAdvance(text) + 12, text))
        if not live:
            out.append(("hint", QFontMetrics(weighted(13, QFont.Normal)).horizontalAdvance(
                "Брось файл, ссылку или текст") + 20, None))
        out.append(("sep", 1, None))
        out.append(("add", self.ADD, None))
        return out

    def boxes(self):
        x, out = self.EDGE + self.PAD, []
        for kind, wide, item in self.parts():
            out.append((kind, QRectF(x, self.EDGE + self.PAD, wide, self.HIGH), item))
            x += wide + self.GAP
        return out

    def relayout(self):
        parts = self.parts()
        wide = sum(w for _, w, _ in parts) + self.GAP * (len(parts) - 1) + 2 * self.PAD + 2 * self.EDGE
        high = self.HIGH + 2 * self.PAD + 2 * self.EDGE
        host = self.parentWidget()
        x = (host.width() - wide) / 2 if host else 0
        y = host.height() - 24 - high + self.EDGE  # низ стекла там же, где был ряд кнопок if host else 0
        self.setGeometry(round(x), round(y), math.ceil(wide), high)
        self.update()

    # --- кадр ---
    def step(self, now):
        dt, self.last = min(.05, now - self.last), now
        busy = False
        for item in list(self.items):
            if item.leaving:
                item.life = toward(item.life, 0.0, dt, .3)
                if item.life <= 0:
                    self.items.remove(item)
            else:
                item.life = toward(item.life, 1.0, dt, .42)
            goal = 1.0 if (self.hot is item and not item.leaving) else 0.0
            item.cross = toward(item.cross, goal, dt, .2)
            busy = busy or item.leaving or item.life < 1 or 0 < item.cross < 1
        self.add_hover = toward(self.add_hover, 1.0 if self.hot == "add" else 0.0, dt, .25)
        busy = busy or 0 < self.add_hover < 1
        if busy:
            self.relayout()

    # --- мышь ---
    def at(self, point):
        for kind, box, item in self.boxes():
            if box.contains(point):
                if kind == "chip":
                    return item
                if kind in ("add", "more"):
                    return kind
        return None

    def over_cross(self, item, point):
        for kind, box, it in self.boxes():
            if it is item:
                return point.x() >= box.right() - 32 and item.cross > .5
        return False

    def mouseMoveEvent(self, event):
        point = event.position()
        hot = self.at(point)
        if hot != self.hot:
            self.hot = hot
            self.setToolTip(("Ещё: " + ", ".join(self.extra[-8:])) if hot == "more"
                            else hot.name if isinstance(hot, Chip) else "")
        pointing = hot == "add" or (isinstance(hot, Chip) and self.over_cross(hot, point))
        self.setCursor(Qt.PointingHandCursor if pointing else Qt.ArrowCursor)

    def leaveEvent(self, event):
        self.hot = None
        self.setCursor(Qt.ArrowCursor)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        event.accept()  # иначе отпускание уйдёт экрану под полкой

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        point = event.position()
        hot = self.at(point)
        if hot == "add":
            self.adding.emit()
        elif isinstance(hot, Chip) and self.over_cross(hot, point):
            self.removed.emit(hot.path)

    # --- рисование ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        base = QRectF(self.rect()).adjusted(self.EDGE, self.EDGE, -self.EDGE, -self.EDGE)
        radius = base.height() / 2
        slab(p, base, radius)
        for kind, box, item in self.boxes():
            if kind == "chip":
                self.paint_chip(p, box, item)
            elif kind == "more":
                p.setPen(colour("mu"))
                p.setFont(weighted(12, QFont.DemiBold))
                p.drawText(box, Qt.AlignCenter, item)
            elif kind == "hint":
                p.setPen(colour("mu"))
                p.setFont(weighted(13, QFont.Normal))
                p.drawText(box, Qt.AlignCenter, "Брось файл, ссылку или текст")
            elif kind == "sep":
                p.fillRect(QRectF(box.left(), box.center().y() - 12, 1, 24), colour("line"))
            elif kind == "add":
                self.paint_add(p, box)

    def paint_chip(self, p, slot, item):
        k = item.life
        if item.leaving:
            scale, lift, alpha = .6 + .4 * ease(k), 0.0, ease(k)
        else:
            scale, lift, alpha = .7 + .3 * spring(k), 10 * (1 - ease(k)), min(1.0, k * 2.5)
        wide = self.full(item)
        box = QRectF(0, 0, wide, self.HIGH)
        p.save()
        p.setOpacity(alpha)
        p.translate(slot.center() + QPointF(0, lift))
        p.scale(scale, scale)
        p.translate(-wide / 2, -self.HIGH / 2)
        p.setClipRect(QRectF(-4, -4, wide + 8, self.HIGH + 8))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 14))
        p.drawRoundedRect(box.translated(0, 1.5), 20, 20)
        p.setBrush(colour("card"))
        p.drawRoundedRect(box, 20, 20)
        tile = QRectF(5, 5, 30, 30)
        p.setBrush(item.tint)
        p.drawRoundedRect(tile, 7, 7)
        if item.kind not in ("link", "text"):  # загнутый уголок только у файлов
            fold = QPainterPath(QPointF(tile.right() - 7, tile.top()))
            fold.lineTo(tile.right(), tile.top() + 7)
            fold.lineTo(tile.right() - 7, tile.top() + 7)
            fold.closeSubpath()
            p.setBrush(QColor(255, 255, 255, 115))
            p.drawPath(fold)
        if item.kind in ("link", "text"):
            draw(p, item.kind, tile.center(), 17, QColor("#ffffff"), 2.0)
        elif item.ext:
            p.setPen(QColor("#ffffff"))
            p.setFont(weighted(9, QFont.ExtraBold))
            p.drawText(tile.adjusted(0, 2, 0, 0), Qt.AlignCenter, item.ext)
        else:  # папка
            p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            folder = QPainterPath(QPointF(12, 14))
            for x, y in ((16, 14), (17.5, 15.5), (24, 15.5), (24, 23), (12, 23)):
                folder.lineTo(x, y)
            folder.closeSubpath()
            p.drawPath(folder.translated(-1, -1))
        p.setPen(colour("fg"))
        p.setFont(self.name_font())
        short = p.fontMetrics().elidedText(item.name, Qt.ElideRight if item.kind == "text" else Qt.ElideMiddle,
                                            self.NAME)
        p.drawText(QRectF(43, 0, self.NAME + 4, self.HIGH), Qt.AlignLeft | Qt.AlignVCenter, short)
        if item.cross > .02:
            shown = ease(item.cross)
            centre = QPointF(wide - 4 - 14, self.HIGH / 2)
            p.setOpacity(alpha * shown)
            hot_cross = self.hot is item
            p.setPen(Qt.NoPen)
            p.setBrush(colour("ac", .14) if hot_cross else colour("soft"))
            p.drawEllipse(centre, 12 * shown, 12 * shown)
            cross(p, centre, 4 * shown, QPen(colour("ac" if hot_cross else "mu"), 1.8,
                                             Qt.SolidLine, Qt.RoundCap))
        p.restore()

    def paint_add(self, p, box):
        h = ease(self.add_hover)
        centre = box.center()
        r = self.ADD / 2 * (1 + .08 * h)
        p.save()
        p.setPen(Qt.NoPen)
        glow = colour("ac", .28 * h)
        p.setBrush(glow)
        p.drawEllipse(centre + QPointF(0, 3), r, r)
        p.setBrush(colour("ac"))
        p.drawEllipse(centre, r, r)
        p.translate(centre)
        p.rotate(90 * h)
        p.setPen(QPen(colour("on"), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-7, 0), QPointF(7, 0))
        p.drawLine(QPointF(0, -7), QPointF(0, 7))
        p.restore()
