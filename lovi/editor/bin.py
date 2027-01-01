"""Материалы Cut: щелчок выбирает, рамкой, Ctrl и Shift выбирают несколько. На ленту — потянуть, двойной щелчок или «плюс»."""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from .ribbon import Ribbon
from .theme import radius, strict


class Bar(QWidget):
    """Строка над плитками: подсказка, а когда что-то выбрано — сколько и что с этим сделать."""
    put = Signal()
    drop = Signal()

    def __init__(self):
        super().__init__()
        self.count, self.t, self.anim, self.hot = 0, 0.0, None, ""
        self.setFixedHeight(42)
        self.setMouseTracking(True)

    def tell(self, count, smooth=True):
        self.count, goal = count or self.count, float(bool(count))       # число дотаивает прежним
        halt(self.anim)
        if smooth and not reduced_motion() and self.isVisible() and goal != self.t:
            self.anim = animate(self, self.t, goal, 180, self.step, QEasingCurve.OutCubic)
        else:
            self.step(goal)

    def step(self, t):
        self.t = t
        self.update()

    def cells(self):
        wide = QFontMetricsF(face(12, 700)).horizontalAdvance("На ленту") + 40
        return {"put": QRectF(self.width() - wide - 40, 4, wide, 34), "drop": QRectF(self.width() - 34, 4, 34, 34)}

    def at(self, spot):
        return next((k for k, b in self.cells().items() if b.contains(spot)), "") if self.t > .5 else ""

    def mouseMoveEvent(self, event):
        hot = self.at(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip({"put": "Вставить у головки по порядку  ·  Enter", "drop": "Убрать из материалов, файлы на диске останутся  ·  Delete"}.get(hot, ""))
            self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mouseReleaseEvent(self, event):
        key = self.at(event.position())
        if key and event.button() == Qt.LeftButton:
            getattr(self, key).emit()

    def paintEvent(self, _):
        p = painter(self)
        if self.t < 1:
            p.setOpacity(1 - self.t)
            text(p, QRectF(2, 2, self.width() - 4, 20), "Потяни на ленту", 13.5, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(2, 21, self.width() - 4, 17), "Или выдели рамкой", 11.5, T["mu"], 500, align=LEFT, elide=True)
        if self.t > 0:
            p.setOpacity(self.t)
            cells = self.cells()
            text(p, QRectF(2, 0, cells["put"].left() - 8, 42), f"Выбрано: {self.count}", 13.5, T["fg"], 700, align=LEFT, elide=True)
            p.setPen(Qt.NoPen)
            for key, box in cells.items():
                p.setBrush(blend(cool(), T["fg"], .09 if self.hot == key else 0))
                p.drawRoundedRect(box, radius(17), radius(17))
            box = cells["put"]
            art.sign(p, "plus", QRectF(box.left() + 11, box.center().y() - 7, 14, 14), T["ac"], 2.4)
            text(p, box.adjusted(30, 0, -8, 0), "На ленту", 12, T["fg"], 700, align=LEFT)
            art.sign(p, "bin", cells["drop"].adjusted(9, 9, -9, -9), T["fg"])


class Bin(QWidget):
    """Плитки материалов. Что выбрано, помнит страница: список перерисовывается, а выбор остаётся."""
    changed = Signal(int)
    insert = Signal(object)              # пути по порядку
    throw = Signal(object)
    asked = Signal(object, QPoint)
    HIGH, LEAST, GAP = 82, 96, 8

    def __init__(self, page, rows):
        super().__init__()
        self.page, self.rows, self.hot, self.plus = page, rows, None, False
        self.pressed = self.frame = self.before = None     # (номер, место); рамка (откуда, куда); что было выбрано до рамки
        self.last = None                                   # от какой плитки тянется выбор с Shift
        page.held &= {row["key"] for row in rows}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAccessibleName("Материалы")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

    # --- где что ---
    def columns(self):
        return max(1, (self.width() + self.GAP) // (self.LEAST + self.GAP))

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * self.GAP) / c
        return QRectF(n % c * (w + self.GAP), n // c * (self.HIGH + self.GAP), w, self.HIGH)

    def showEvent(self, _):
        self.fit()

    def resizeEvent(self, _):
        self.fit()

    def fit(self):
        """Плитки — сколько нужно, а ниже всё свободное место тоже наше: с него удобно начинать рамку."""
        self.setMinimumHeight(max(self.HIGH, -(-len(self.rows) // self.columns()) * (self.HIGH + self.GAP)))

    def hit(self, at):
        return next((n for n in range(len(self.rows)) if self.cell(n).contains(at)), None)

    def plus_box(self, n):
        box = self.cell(n)
        return QRectF(box.right() - 33, box.top() + 7, 26, 26)

    def picked(self):
        """Выбранное в том порядке, как лежат плитки."""
        return [row["key"] for row in self.rows if row["key"] in self.page.held]

    def choose(self, keys):
        if set(keys) != self.page.held:
            self.page.held = set(keys)
            self.changed.emit(len(self.page.held))
            self.update()

    # --- мышь ---
    def mousePressEvent(self, event):
        at, n, mods = event.position(), self.hit(event.position()), event.modifiers()
        if event.button() != Qt.LeftButton:
            return
        if n is None:
            self.before = set(self.page.held) if mods & (Qt.ControlModifier | Qt.ShiftModifier) else set()
            self.frame = at, at
            return self.choose(self.before)
        if self.plus_box(n).contains(at):
            return self.insert.emit([self.rows[n]["key"]])
        key = self.rows[n]["key"]
        if mods & Qt.ShiftModifier and self.last is not None and self.last < len(self.rows):
            a, b = sorted((self.last, n))
            return self.choose({row["key"] for row in self.rows[a:b + 1]} | (self.page.held if mods & Qt.ControlModifier else set()))
        self.last = n
        if mods & Qt.ControlModifier:
            return self.choose(self.page.held ^ {key})
        self.pressed = n, at
        if key not in self.page.held:
            self.choose({key})

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.frame is not None:
            if not event.buttons() & Qt.LeftButton:          # отпустили мимо окна
                return self.let_go()
            self.frame = self.frame[0], at
            box = QRectF(self.frame[0], at).normalized()
            self.choose(self.before | {row["key"] for n, row in enumerate(self.rows) if self.cell(n).intersects(box)})
            area = self.parentWidget()
            while area is not None and not isinstance(area, QScrollArea):
                area = area.parentWidget()
            if area is not None:
                spot = self.mapTo(area.widget(), at.toPoint())
                area.ensureVisible(spot.x(), spot.y(), 0, 24)
            return self.update()
        if self.pressed and event.buttons() & Qt.LeftButton:
            if (at - self.pressed[1]).manhattanLength() > 8:
                self.carry(self.pressed[0])
            return
        hot = self.hit(at)
        plus = hot is not None and self.plus_box(hot).contains(at)
        if (hot, plus) != (self.hot, self.plus):
            self.hot, self.plus = hot, plus
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.setToolTip("Вставить у головки" if plus else self.rows[hot].get("tip", "") if hot is not None else "")
            self.update()

    def mouseReleaseEvent(self, event):
        pressed = self.pressed
        if self.frame is not None:
            return self.let_go()
        self.pressed = None
        if pressed and self.hit(event.position()) == pressed[0]:       # щёлкнули по одному из выбранных: остаётся он один
            self.choose({self.rows[pressed[0]]["key"]})

    def mouseDoubleClickEvent(self, event):
        n = self.hit(event.position())
        if n is not None and event.button() == Qt.LeftButton and not self.plus_box(n).contains(event.position()):
            self.pressed = None
            self.insert.emit([self.rows[n]["key"]])

    def let_go(self):
        self.frame = self.before = self.pressed = None
        self.update()

    def leaveEvent(self, _):
        self.hot, self.plus = None, False
        self.update()

    def hideEvent(self, _):
        self.let_go()

    def carry(self, n):
        keys, self.pressed = self.picked(), None
        shot = QPixmap.fromImage(self.rows[n]["shot"]).scaled(96, 54, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, 96, 54)
        if len(keys) > 1:                                              # стопка и сколько в ней
            pile = QPixmap(116, 74)
            pile.fill(Qt.transparent)
            p = QPainter(pile)
            p.setRenderHint(QPainter.Antialiasing)
            for k in range(min(2, len(keys) - 1), 0, -1):
                p.setOpacity(.75 - .25 * k)
                p.fillRect(QRectF(5 * k, 12 + 5 * k, 96, 54), QColor(T["mu"]))
            p.setOpacity(1)
            p.drawPixmap(0, 12, shot)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QRectF(84, 0, 26, 26))
            text(p, QRectF(84, 0, 26, 26), str(len(keys)), 12, T["on"], 800)
            p.end()
            shot = pile
        drag = QDrag(self)
        drag.setMimeData(Ribbon.parcel(*keys))
        drag.setPixmap(shot)
        drag.setHotSpot(QPoint(48, 27))
        drag.exec(Qt.CopyAction)

    def contextMenuEvent(self, event):
        n = self.hit(QPointF(event.pos()))
        if n is not None:
            if self.rows[n]["key"] not in self.page.held:
                self.choose({self.rows[n]["key"]})
            self.asked.emit(self.picked(), event.globalPos())

    def keyPressEvent(self, event):
        code = event.key()
        if event.modifiers() & Qt.ControlModifier and (code == Qt.Key_A or event.nativeVirtualKey() == 0x41):      # и в русской раскладке
            return self.choose({row["key"] for row in self.rows})
        if self.page.held:
            if code in (Qt.Key_Delete, Qt.Key_Backspace):
                return self.throw.emit(self.picked())
            if code in (Qt.Key_Return, Qt.Key_Enter):
                return self.insert.emit(self.picked())
            if code == Qt.Key_Escape:
                return self.choose(set())
        super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, event):
        from .side import Grid, tile
        p, seen = painter(self), QRectF(event.rect())
        for n, row in enumerate(self.rows):
            box = self.cell(n)
            if not box.intersects(seen):
                continue
            hot, on = self.hot == n, row["key"] in self.page.held
            tile(p, box, row, hot, on, lambda p, pane: Grid.cover(p, pane, row["shot"]))
            if hot and self.frame is None:
                spot = self.plus_box(n)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if self.plus else QColor(0, 0, 0, 165))
                p.drawEllipse(spot)
                art.sign(p, "plus", spot.adjusted(6, 6, -6, -6), T["on"] if self.plus else "#FFFFFF", 2.6)
        if self.frame is not None:
            tone = QColor(T["ac"])
            p.setPen(QPen(tone, 1.4))
            tone.setAlpha(36)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(*self.frame).normalized(), radius(6), radius(6))


strict(Bar, Bin)
