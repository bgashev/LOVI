"""«Находка»: белый список набрал мусора. Карточка показывает, что нашлось и почему; что оставить,
снимают галочкой. Сами ничего не стираем."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..llm.edges import Edges
from ..studio import text
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import art
from .board import blend
from .panel import LEFT, Flat, scroller

HEAD, ROW, FOOT, PAD = 62, 48, 50, 12

art.PATHS.update({"junk:bin": "M4 7h16M10 4h4M6 7l1 13h10l1-13M10 11v5M14 11v5",
                  "junk:keep": "M12 3l8 3v5c0 5-3.500 8.500-8 10-4.500-1.500-8-5-8-10V6zM8.500 12l2.500 2.500 4.500-5"})


def strange(n: int) -> str:
    """«1 странное слово», «3 странных слова», «5 странных слов»."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} странное слово"
    few = n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14)
    return f"{n} странных {'слова' if few else 'слов'}"


class Rows(QWidget):
    toggled = Signal()

    def __init__(self):
        super().__init__()
        self.odd, self.off, self.hot = {}, set(), None
        self.setMouseTracking(True)
        self.setAccessibleName("Подозрительные слова")

    def put(self, odd):
        self.odd = dict(odd)
        self.off &= set(self.odd)
        self.setMinimumHeight(len(self.odd) * ROW)
        self.update()

    def picked(self):
        return [word for word in self.odd if word not in self.off]

    def spot(self, n):
        return QRectF(0, n * ROW, self.width(), ROW - 6)

    def at(self, point):
        return next((w for n, w in enumerate(self.odd) if self.spot(n).contains(point)), None)

    def mouseMoveEvent(self, event):
        hot = self.at(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mouseReleaseEvent(self, event):
        word = self.at(event.position())
        if word:
            self.off ^= {word}
            self.toggled.emit()
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for n, (word, why) in enumerate(self.odd.items()):
            box, on = self.spot(n), word not in self.off
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], T["fg"], .08 if word == self.hot else .02))
            p.drawRoundedRect(box, 14, 14)
            p.setOpacity(1.0 if on else .5)
            wide = box.width() - 56
            text(p, QRectF(box.left() + 14, box.top() + 4, wide, 18), word, 13.5, T["fg"], 800, align=LEFT, elide=True)
            text(p, QRectF(box.left() + 14, box.top() + 22, wide, 16), why, 11.5, T["mu"], 500, align=LEFT, elide=True)
            p.setOpacity(1)
            mark = QRectF(box.right() - 34, box.center().y() - 11, 22, 22)
            p.setBrush(QColor(T["ac"]) if on else cool())
            p.drawRoundedRect(mark, 7, 7)
            if on:
                art.sign(p, "ok", mark.adjusted(4, 4, -4, -4), QColor("#ffffff"), 2.6)


class Find(QWidget):
    grown = Signal()            # высота карточки изменилась: соседям пора подвинуться

    def __init__(self, sweep, stay, parent):
        super().__init__(parent)
        self.t, self.count, self.anim = 0.0, 0, None
        self.rows = Rows()
        self.rows.toggled.connect(self.label)
        self.area = scroller(self.rows, self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 24))
        self.sweep = Flat("Убрать", "junk:bin", True, sweep, 36)
        self.stay = Flat("Оставить все", "junk:keep", False, stay, 36)
        for item in (self.sweep, self.stay):
            item.setParent(self)
        self.hide()

    def full(self):
        return HEAD + len(self.rows.odd) * ROW + FOOT

    def put(self, odd):
        had, self.count = self.count, len(odd)
        if odd:
            self.rows.put(odd)
            self.label()
            for item in (self.sweep, self.stay):
                item.show()
            if not had:
                self.move_to(1.0)
        elif had:                   # разобрано: кнопки уходят сразу, карточка складывается
            for item in (self.sweep, self.stay):
                item.hide()
            self.move_to(0.0)
        self.update()

    def label(self):
        n = len(self.rows.picked())
        self.sweep.setText(f"Убрать {n}")
        self.sweep.setFixedWidth(self.sweep.needs(self.sweep.text()))
        self.sweep.setEnabled(n > 0)
        self.place()

    def move_to(self, goal):
        if self.anim is not None:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        if reduced_motion() or not self.parentWidget().isVisible():
            return self.step(goal)
        self.anim = animate(self, self.t, goal, 360, self.step, QEasingCurve.OutCubic)

    def step(self, value):
        self.t = value
        self.grown.emit()
        self.update()

    def place(self):
        wide, high = self.width(), self.height()
        self.area.setGeometry(PAD, HEAD, wide - 2 * PAD, max(0, min(high - HEAD - FOOT, len(self.rows.odd) * ROW)))
        y = self.full_height_shown() - FOOT + 4
        self.stay.setText("Оставить все")
        self.stay.setFixedWidth(self.stay.needs("Оставить все"))
        if self.sweep.width() + 8 + self.stay.width() > wide - 2 * PAD:      # узко — короче, но целиком
            self.stay.setText("Оставить")
            self.stay.setFixedWidth(self.stay.needs("Оставить"))
        self.sweep.move(PAD, y)
        self.stay.move(PAD + self.sweep.width() + 8, y)

    def full_height_shown(self):
        return min(self.full(), max(self.height(), HEAD + FOOT))

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(min(1.0, self.t))
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["ac"], .16))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        tile = QRectF(PAD, 13, 36, 36)
        p.setBrush(blend(T["card"], T["ac"], .32))
        p.drawRoundedRect(tile, 12, 12)
        art.sign(p, "broom", tile.adjusted(8, 8, -8, -8), T["ac"], 2)
        wide = self.width() - 60 - PAD
        title = f"Нашёл {strange(self.count)}" if self.count else "Разобрано"
        text(p, QRectF(58, 13, wide, 20), title, 14, T["fg"], 800, align=LEFT, elide=True)
        text(p, QRectF(58, 33, wide, 17), "Что оставить — без галочки", 11.5, T["mu"], 500, align=LEFT, elide=True)
