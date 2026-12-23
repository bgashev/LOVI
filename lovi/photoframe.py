"""Одна рамка на все режимы «LOVI Photo»: снимок слева, справа колонка складок, снизу главная кнопка."""
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainterPath, QRegion
from PySide6.QtWidgets import QAbstractButton, QScrollArea, QFrame, QVBoxLayout, QWidget

from .cutoutparts import halt_anim
from .parts import font
from .toolparts import blend, heading, painter
from .voiceparts import cool
from .widgets import T, animate

WIDE, IN = 296, 260            # колонка и то, что лежит внутри складки
RIGHT, LOW, GAP = 18, 18, 20
HEAD = 54                      # от верха шапки до снимка
GO = 52
SWING = QEasingCurve.OutCubic


def folded(page):
    """Спрятана ли колонка: помнит оболочка, одинаково для всех режимов."""
    return bool(getattr(page.parentWidget(), "aside", False))


def slid(page):
    """0 — колонка на месте, 1 — уехала за край; между ними она едет."""
    return float(getattr(page.parentWidget(), "gone_", 0.0))


def column(page, top):
    x = page.width() - RIGHT - WIDE + int((WIDE + RIGHT + 6) * slid(page))
    return QRect(x, top + HEAD, WIDE, page.height() - top - HEAD - LOW)


def stage(page, top, side, strip=False):
    """Место снимка. strip — под ним лента: фото больше одного."""
    here, gone = page.width() - RIGHT - WIDE - GAP, page.width() - RIGHT - 10
    right = int(here + (gone - here) * slid(page))
    return QRect(side, top + HEAD, right - side, page.height() - top - HEAD - LOW - (66 if strip else 0))


class Handle(QAbstractButton):
    """Язычок у колонки: спрятать настройки и вернуть."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setFixedSize(20, 54)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(self.flip)

    def flip(self):
        hub = self.page.parentWidget()
        hub.aside = not getattr(hub, "aside", False)
        halt_anim(getattr(hub, "sliding", None))

        def go(v):
            hub.gone_ = v
            self.page.arrange()
            self.page.update()
        hub.sliding = animate(hub, getattr(hub, "gone_", 0.0), 1.0 if hub.aside else 0.0, 280, go, SWING)

    def place(self, top):
        off = folded(self.page)
        side = column(self.page, top)
        x = min(side.x() - 20, self.page.width() - 22)
        self.move(x, side.center().y() - 27)
        words = "Показать настройки" if off else "Спрятать настройки"
        self.setToolTip(words)
        self.setAccessibleName(words)
        self.raise_()

    def paintEvent(self, _):
        from .llm import lens
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]) if self.underMouse() else cool())
        p.drawRoundedRect(QRectF(1, 0, 18, 54), 9, 9)
        lens.draw(p, "left" if folded(self.page) else "right", QPointF(10, 27), 13, QColor(T["fg" if self.underMouse() else "mu"]), 2.0)


class Fold(QWidget):
    """Раздел: значок, название, сколько в нём изменено, «сбросить» и содержимое."""
    opened, wiped = Signal(str), Signal(str)
    HEAD = 46

    def __init__(self, key, title, glyph, body, wipe=False):
        super().__init__()
        self.key, self.title, self.glyph, self.body, self.can_wipe = key, title, glyph, body, wipe
        self.count, self.open, self.turn, self.anim, self.hot = 0, False, 0.0, None, ""
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(title)
        body.setParent(self)
        body.hide()
        self.setFixedWidth(WIDE - 12)
        self.resettle()

    def tall(self):
        return self.body.sizeHint().height() + 14

    def resettle(self):
        """Содержимое сменило рост или раскрытие сдвинулось."""
        self.body.setGeometry((self.width() - IN) // 2, self.HEAD, IN, self.body.sizeHint().height())
        self.setFixedHeight(int(round(self.HEAD + self.tall() * self.turn)))

    def set_open(self, on, moving=True):
        if on == self.open:
            return
        self.open = on
        halt_anim(self.anim)
        if on:
            self.body.show()
        if moving and self.isVisible():
            self.anim = animate(self, self.turn, 1.0 if on else 0.0, 300, self._turn, SWING)
        else:
            self._turn(1.0 if on else 0.0)

    def _turn(self, v):
        self.turn = v
        if v <= .001 and not self.open:
            self.body.hide()
        self.resettle()
        self.update()

    def show_count(self, count):
        if count != self.count:
            self.count = count
            self.update()

    def wipe_box(self):
        return QRectF(self.width() - 116, 8, 76, 30)

    def under(self, at):
        if at.y() > self.HEAD:
            return ""
        return "wipe" if self.can_wipe and self.open and self.count and self.wipe_box().contains(at) else "head"

    def mouseMoveEvent(self, event):
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mousePressEvent(self, event):
        hot = self.under(event.position())
        if event.button() == Qt.LeftButton and hot:
            (self.wiped if hot == "wipe" else self.opened).emit(self.key)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.opened.emit(self.key)
        super().keyPressEvent(event)

    def paintEvent(self, _):
        from .llm import lens
        p = painter(self)
        if self.turn > .01:
            back = QColor(T["card"])
            back.setAlphaF(self.turn)
            p.setPen(Qt.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        elif self.hot or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 2, 0, -2), 20, 20)
        lens.draw(p, self.glyph, QPointF(25, self.HEAD / 2), 18, QColor(T["ac"] if self.open else T["fg"]), 1.9)
        p.setFont(heading(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(46, 0, 160, self.HEAD), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        if self.count:
            p.setFont(font(11, True))
            p.setPen(QColor(T["ac"] if not self.open or self.hot == "wipe" or not self.can_wipe else T["mu"]))
            words = "сбросить" if self.open and self.can_wipe else str(self.count)
            p.drawText(QRectF(self.width() - 116, 0, 76, self.HEAD), Qt.AlignRight | Qt.AlignVCenter, words)
        p.save()
        p.translate(self.width() - 22, self.HEAD / 2)
        p.rotate(90 + 180 * self.turn)
        lens.draw(p, "right", QPointF(0, 0), 13, QColor(T["mu"]), 2.0)
        p.restore()


class Folds(QWidget):
    """Стопка складок на светлой подложке; раскрыта одна."""
    changed = Signal(str)          # какая раскрыта, "" — никакая

    def __init__(self, page):
        super().__init__(page)
        self.items, self.now = {}, ""
        inside = QWidget()
        self.box = QVBoxLayout(inside)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(2)
        self.box.addStretch()
        self.area = QScrollArea(self)
        self.area.setWidget(inside)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.setFixedWidth(WIDE)

    def add(self, key, title, glyph, body, wipe=False):
        fold = Fold(key, title, glyph, body, wipe)
        fold.opened.connect(self.toggle)
        self.items[key] = fold
        self.box.insertWidget(self.box.count() - 1, fold)
        return fold

    def toggle(self, key):
        self.show_one("" if key == self.now else key)

    def show_one(self, key, moving=True):
        if key == self.now:
            return
        self.now = key
        for name, fold in self.items.items():
            fold.set_open(name == key, moving)
        if key:
            fold = self.items[key]
            fold.resettle()
            if moving:
                QTimer.singleShot(320, fold, lambda: self.reveal(fold))
        self.changed.emit(key)

    def reveal(self, fold):
        """Подкрутить так, чтобы раскрытый раздел был виден целиком, а если не лезет — с заголовка."""
        bar, view = self.area.verticalScrollBar(), self.area.viewport().height()
        top, low = fold.y(), fold.y() + fold.height()
        goal = bar.value()
        if low > goal + view:
            goal = low - view
        goal = min(goal, top)
        if goal != bar.value():
            animate(self, bar.value(), goal, 200, lambda v: bar.setValue(int(v)))

    def resizeEvent(self, _):
        self.area.setGeometry(6, 6, self.width() - 12, self.height() - 12)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.area.rect()), 20, 20)
        self.area.setMask(QRegion(clip.toFillPolygon().toPolygon()))

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["bg"], T["card"], .55))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
