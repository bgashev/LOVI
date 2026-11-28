"""«Остров»: переключатель разделов внизу главного экрана.

В покое это маленькая капсула с названием раздела. Под курсором она растягивается
гармошкой, и пункты разъезжаются из середины. Когда над окном держат файл, остров
расходится на две цели: «Конвертировать» и «Сжать»."""
import os

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .smart import halt
from .widgets import T, animate

LOADER, CONVERTER, COMPRESSOR = range(3)
NAMES = ("Загрузчик", "Конвертер", "Компрессор")
GLYPHS = ("down", "swap", "pack")
ZONES = ((CONVERTER, "Конвертировать"), (COMPRESSOR, "Сжать"))
REST, OPEN, ZONE = (176, 44), (372, 52), (164, 52)
STEP, APART = 120, 88   # шаг пунктов и разлёт целей от середины
PAD, BOTTOM = 18, 20    # поле под тень и отступ от низа окна

# значки в клетке 24×24
LINES = {
    "down": [[(12, 4), (12, 19)], [(6, 13), (12, 19), (18, 13)]],
    "swap": [[(4, 8), (19, 8), (15, 4)], [(20, 16), (5, 16), (9, 20)]],
    "pack": [[(4, 10), (10, 10), (10, 4)], [(20, 10), (14, 10), (14, 4)],
             [(4, 14), (10, 14), (10, 20)], [(20, 14), (14, 14), (14, 20)]],
}


def glyph(p, kind, center, size, color, weight=1.9, angle=0.0):
    p.save()
    p.translate(center)
    p.rotate(angle)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setPen(QPen(color, weight, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    for line in LINES[kind]:
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(*point)
        p.drawPath(path)
    p.restore()


def faded(name, alpha):
    color = QColor(T[name])
    color.setAlphaF(min(max(alpha, 0.0), 1.0) * color.alphaF())
    return color


def mix(a, b, t):
    return a + (b - a) * t


def clamp(value):
    return min(max(value, 0.0), 1.0)


class Island(QWidget):
    picked = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Разделы LOVI")
        self.current = LOADER
        self.open = self.hunt = 0.0      # 0..1, у пружины может чуть перелетать
        self.opened = self.hunting = False
        self.over = -1                   # пункт или цель под курсором
        self.glow = [0.0, 0.0, 0.0]      # подсветка под курсором
        self.cool = False                # после выбора не раскрываться, пока не увели мышь
        self.anims = {}
        self.area = (parent.width(), parent.height(), 1.0)
        self.closer = QTimer(self)
        self.closer.setSingleShot(True)
        self.closer.timeout.connect(lambda: self.set_open(False))

    # --- состояния -------------------------------------------------------
    def tween(self, key, start, end, ms, apply, spring=0.0):
        halt(self.anims.get(key))
        curve = QEasingCurve(QEasingCurve.OutBack if spring else QEasingCurve.OutCubic)
        if spring:
            curve.setOvershoot(spring)

        def step(value):
            apply(value)
            self.fit()

        self.anims[key] = animate(self, float(start), float(end), ms, step, curve)

    def set_open(self, value):
        self.closer.stop()
        if value == self.opened:
            return
        self.opened = value
        if not value:
            self.hover(-1)
        self.tween("open", self.open, value, 520 if value else 380,
                   lambda v: setattr(self, "open", v), 1.1 if value else 0.0)

    def set_hunt(self, value):
        if value == self.hunting:
            return
        if value:
            self.set_open(False)
        self.hunting = value
        self.hover(-1)
        self.tween("hunt", self.hunt, value, 480 if value else 320,
                   lambda v: setattr(self, "hunt", v), 1.3 if value else 0.0)

    def set_current(self, index):
        self.current = index
        self.setAccessibleName(f"Разделы LOVI, открыт {NAMES[index]}")
        self.update()

    def hover(self, index):
        if index == self.over:
            return
        self.over = index
        for i in range(3):
            def apply(v, i=i):
                self.glow[i] = v
            self.tween(f"glow{i}", self.glow[i], i == index, 220, apply)
        self.setCursor(Qt.PointingHandCursor if index >= 0 else Qt.ArrowCursor)

    # --- геометрия -------------------------------------------------------
    def body(self):
        """Ширина и высота капсулы сейчас."""
        return mix(REST[0], OPEN[0], self.open), mix(REST[1], OPEN[1], self.open)

    blocked = False  # конвертер занял весь экран

    def place(self, width, height, shown):
        self.area = (width, height, shown)
        self.setVisible(shown > .01 and not self.blocked)
        if shown <= .01:
            self.closer.stop()
            self.opened = self.hunting = False
            self.open = self.hunt = 0.0
        self.fit()

    def fit(self):
        """Виджет ровно по капсуле, чтобы не перехватывать клики вокруг неё."""
        width, height, shown = self.area
        w, h = self.body()
        hunt = clamp(self.hunt)
        w = max(w, mix(w, 2 * APART + ZONE[0] + 24, hunt))
        h = max(h, mix(h, ZONE[1], hunt))
        box_w, box_h = int(w) + 2 * PAD, int(h) + 2 * PAD
        sink = (1 - shown) * 90
        self.setGeometry((width - box_w) // 2, int(height - BOTTOM - h - PAD + sink),
                         box_w, box_h)
        self.update()

    def base(self):
        return QPointF(self.width() / 2, self.height() - PAD)

    def shape(self):
        w, h = self.body()
        base = self.base()
        return QRectF(base.x() - w / 2, base.y() - h, w, h)

    def item_rect(self, index):
        base, k = self.base(), clamp(self.open)
        scale = .6 + .4 * self.open
        w, h = 118 * scale, 42 * scale
        cx = base.x() + (index - 1) * STEP * self.open
        cy = base.y() - mix(REST[1], OPEN[1], k) / 2
        return QRectF(cx - w / 2, cy - h / 2, w, h)

    def zone_rect(self, index):
        """Цель для файла: index 0 конвертер, 1 компрессор."""
        base, w, h = self.base(), self.body()[0], self.body()[1]
        side = 1 if index else -1
        width = mix(w, ZONE[0], clamp(self.hunt)) * (1 + .03 * self.glow[index])
        height = mix(h, ZONE[1], clamp(self.hunt)) * (1 + .06 * self.glow[index])
        cx = base.x() + side * APART * self.hunt
        cy = base.y() - mix(h, ZONE[1], clamp(self.hunt)) / 2
        return QRectF(cx - width / 2, cy - height / 2, width, height)

    def zone_at(self, point):
        """Раздел, на цель которого указывает точка в координатах окна, или None."""
        if not self.hunting:
            return None
        local = QPointF(point) - QPointF(self.pos())
        for i, (section, _) in enumerate(ZONES):
            if self.zone_rect(i).adjusted(-6, -16, 6, 16).contains(local):
                return section
        return None

    def drag_at(self, point):
        section = self.zone_at(point)
        self.hover(-1 if section is None else section - 1)
        return section

    # --- мышь и клавиши ---------------------------------------------------
    def index_at(self, point):
        if self.opened and self.open > .5:
            for i in range(3):
                if self.item_rect(i).adjusted(0, -4, 0, 4).contains(point):
                    return i
        return -1

    def mouseMoveEvent(self, event):
        if self.hunting:
            return
        inside = self.shape().adjusted(-4, -4, 4, 4).contains(event.position())
        if inside:
            self.closer.stop()
            if not self.cool:
                self.set_open(True)
        elif self.opened and not self.closer.isActive():
            self.closer.start(240)
        self.hover(self.index_at(event.position()))

    def leaveEvent(self, _):
        self.cool = False
        self.hover(-1)
        if self.opened:
            self.closer.start(240)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.shape().contains(event.position()):
            return event.ignore()
        index = self.index_at(event.position())
        if index >= 0:
            self.choose(index)
        else:
            self.cool = False
            self.set_open(True)

    def choose(self, index):
        self.cool = True
        self.set_current(index)
        self.picked.emit(index)
        self.closer.start(260)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right):
            self.set_open(True)
            index = (self.current + (1 if key == Qt.Key_Right else -1)) % 3
            self.set_current(index)
            self.picked.emit(index)
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.set_open(not self.opened)
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, _):
        self.set_open(False)

    # --- рисунок -----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        hunt = clamp(self.hunt)
        if hunt > .001:
            shapes = [self.zone_rect(0), self.zone_rect(1)]
        else:
            shapes = [self.shape()]
        body = QPainterPath()
        body.setFillRule(Qt.WindingFill)
        for rect in shapes:
            part = QPainterPath()
            part.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
            body = body.united(part)
        p.setPen(Qt.NoPen)
        for spread in (12, 8, 4):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 7))
            for rect in shapes:
                r = rect.adjusted(-spread, -spread + 5, spread, spread + 3)
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(body, QColor(T["fg"]))
        if hunt > .001:
            for i, (section, text) in enumerate(ZONES):
                rect = self.zone_rect(i)
                if self.glow[i] > .01:
                    p.setBrush(faded("ac", self.glow[i]))
                    p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
                color = QColor(T["on" if self.over == i else "bg"])
                color.setAlphaF(clamp(hunt * 1.6 - .6))
                self.caption(p, rect.center(), GLYPHS[section], text, color,
                             18 * (1 + .3 * self.glow[i]))
                p.setPen(Qt.NoPen)
        rest = clamp(1 - self.open * 2.5) * clamp(1 - hunt * 2.5)
        if rest > .01:
            self.paint_rest(p, rest)
        shown = clamp((self.open - .25) / .6) * (1 - hunt)
        if shown > .01:
            p.setClipPath(body)
            for i in range(3):
                rect = self.item_rect(i)
                p.setPen(Qt.NoPen)
                if i == self.current:
                    p.setBrush(faded("ac", shown))
                else:
                    p.setBrush(faded("bg", .15 * self.glow[i] * shown))
                p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
                color = faded("on" if i == self.current else "bg", shown)
                lift = self.glow[i]
                self.caption(p, rect.center(), GLYPHS[i], NAMES[i], color,
                             18 * (1 + .18 * lift), -18 * lift)
        if self.hasFocus():
            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            r = self.shape().adjusted(-3, -3, 3, 3)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)

    def caption(self, p, center, kind, text, color, size=18.0, angle=0.0):
        """Значок и подпись одной группой по центру."""
        p.setFont(font(13))
        wide = QFontMetricsF(p.font()).horizontalAdvance(text)
        left = center.x() - (18 + 7 + wide) / 2
        glyph(p, kind, QPointF(left + 9, center.y()), size, color, angle=angle)
        p.setPen(color)
        p.drawText(QRectF(left + 25, center.y() - 12, wide + 4, 24),
                   Qt.AlignLeft | Qt.AlignVCenter, text)

    def paint_rest(self, p, alpha):
        base = self.base()
        cy = base.y() - self.body()[1] / 2
        p.setFont(font(13))
        wide = QFontMetricsF(p.font()).horizontalAdvance(NAMES[self.current])
        dots = 14 + 2 * 5 + 2 * 4
        left = base.x() - (18 + 9 + wide + 13 + dots) / 2
        color = faded("bg", alpha)
        glyph(p, GLYPHS[self.current], QPointF(left + 9, cy), 18, color)
        p.setPen(color)
        p.drawText(QRectF(left + 27, cy - 12, wide + 4, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   NAMES[self.current])
        x = left + 27 + wide + 13
        p.setPen(Qt.NoPen)
        for i in range(3):
            width = 14 if i == self.current else 5
            p.setBrush(faded("ac" if i == self.current else "bg",
                             alpha * (1 if i == self.current else .3)))
            p.drawRoundedRect(QRectF(x, cy - 2.5, width, 5), 2.5, 2.5)
            x += width + 4


def describe_files(paths):
    """«отпуск.mov · 1,2 ГБ» или «3 файла · 48 МБ»."""
    size = float(sum(os.path.getsize(p) for p in paths if os.path.isfile(p)))
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024 or unit == "ГБ":
            break
        size /= 1024
    weight = f"{size:.1f}".replace(".", ",").replace(",0", "") + " " + unit
    count = len(paths)
    if count == 1:
        return f"{os.path.basename(paths[0].rstrip('/' + os.sep))} · {weight}"
    word = ("файл" if count % 10 == 1 and count % 100 != 11 else
            "файла" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "файлов")
    return f"{count} {word} · {weight}"


class Soon(QWidget):
    """Место будущих разделов: поле для файлов с пометкой «скоро»."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.text = ""
        self.grow = 1.0
        self.anim = None
        self.tag = True  # пометка «скоро»

    def show_text(self, text, loaded=False):
        self.text, self.loaded = text, loaded
        self.setAccessibleName(text)
        halt(self.anim)
        curve = QEasingCurve(QEasingCurve.OutBack)

        def step(v):
            self.grow = v
            self.update()

        self.grow = 0.0
        self.anim = animate(self, 0.0, 1.0, 560, step, curve)

    def paintEvent(self, _):
        if not self.text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        width = mix(420, 520, self.grow)
        rect = QRectF((self.width() - width) / 2, 1.5, width, 60)
        pen = QPen(QColor(T["ac" if self.loaded else "line"]), 1.5, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect, 30, 30)
        if self.tag:
            tag = QRectF(rect.right() - 92, rect.center().y() - 15, 80, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(tag, 15, 15)
            p.setFont(font(12))
            p.setPen(QColor(T["mu"]))
            p.drawText(tag, Qt.AlignCenter, "СКОРО")
        p.setFont(font(15, self.loaded))
        p.setPen(faded("fg" if self.loaded else "mu", clamp(self.grow)))
        room = QRectF(rect.left() + 26, rect.top(), rect.width() - (132 if self.tag else 52),
                      rect.height())
        text = QFontMetricsF(p.font()).elidedText(self.text, Qt.ElideMiddle, room.width())
        p.drawText(room, (Qt.AlignLeft if self.tag else Qt.AlignHCenter) | Qt.AlignVCenter, text)
