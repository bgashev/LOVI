"""Общие части окон Cut «Экспорт» и «Новый ролик»: затемнение с карточкой, вкладки и выпадающие списки."""
from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..hotkey import art
from ..hotkey.panel import LEFT
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, reduced_motion
from .theme import dark, radius, strict

ROW = 32


def field_style():
    return (f"QLineEdit {{ background: {T['bg']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 7px; padding: 0 10px; font-size: 13px; selection-background-color: {T['line']}; selection-color: {T['fg']}; }}"
            f"QLineEdit:focus {{ border-color: {T['mu']}; }}")


def field(value="", wide=None):
    with dark():
        one = QLineEdit(value)
        one.setFixedHeight(30)
        if wide:
            one.setFixedWidth(wide)
        one.setStyleSheet(field_style())
    return one


def span_of(word):
    """Ширина слова вместе с капсулой: «MP4 · H.264» — это «MP4» и капсула «H.264»."""
    main, _, tag = word.partition(" · ")
    wide = QFontMetricsF(face(12.5, 600)).horizontalAdvance(main)
    return wide + (QFontMetricsF(face(10, 600)).horizontalAdvance(tag) + 21 if tag else 0)


def named(p, box, word, weight):
    """Слово, а подробность после «·» — мелко в едва заметной капсуле."""
    main, _, tag = word.partition(" · ")
    text(p, box, main, 12.5, T["fg"], weight, align=LEFT, elide=True)
    if tag:
        left = box.left() + QFontMetricsF(face(12.5, weight)).horizontalAdvance(main) + 8
        pill = QRectF(left, box.center().y() - 8, QFontMetricsF(face(10, 600)).horizontalAdvance(tag) + 13, 16)
        soft = QColor(T["fg"])
        soft.setAlpha(20)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(pill, 8, 8)
        text(p, pill, tag, 10, T["mu"], 600)


def glide(owner, slot, ms=170):
    run = QVariantAnimation(owner)
    run.setDuration(ms)
    run.setEasingCurve(QEasingCurve.OutCubic)
    run.valueChanged.connect(slot)
    return run


class Label(QWidget):
    def __init__(self, words, icon="", dim=False, right=False):
        super().__init__()
        self.words, self.icon, self.dim, self.right = words, icon, dim, right
        self.setFixedHeight(20)

    def put(self, words):
        self.words = words
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        left = 0
        if self.icon:
            art.sign(p, self.icon, QRectF(0, 3, 14, 14), T["mu"], 1.8)
            left = 20
        box = QRectF(left, 0, self.width() - left, 20)
        text(p, box, self.words, 11 if self.dim else 12, T["mu"] if self.dim else T["fg"], 500 if self.dim else 700,
             align=Qt.AlignRight | Qt.AlignVCenter if self.right else LEFT, elide=True)


def row(words, icon, control, stretch=False):
    """Строка настройки: значок и подпись слева, выбор справа."""
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    name = Label(words, icon, True)
    name.setFixedWidth(128)
    line.addWidget(name)
    line.addWidget(control, 1)
    if stretch:
        line.addStretch()
    box.setFixedHeight(ROW)
    return box


def toggle(words, icon, flip):
    """Строка с выключателем: значок и слова слева, выключатель справа."""
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    line.addWidget(Label(words, icon, True), 1)
    line.addWidget(flip)
    box.setFixedHeight(ROW)
    return box


class Table(QWidget):
    """Сводка: что получится, строками «что — значение»."""

    def __init__(self, count):
        super().__init__()
        self.rows = []
        self.setFixedHeight(count * 24 + 2)

    def put(self, rows):
        self.rows = rows
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, radius(8), radius(8))
        for n, (name, value) in enumerate(self.rows):
            y = 1 + n * 24
            if n:
                p.fillRect(QRectF(1, y, self.width() - 2, 1), QColor(T["line"]))
            text(p, QRectF(10, y, 90, 24), name, 11.5, T["mu"], 500, align=LEFT)
            text(p, QRectF(80, y, self.width() - 90, 24), value, 11.5, T["fg"], 700, align=Qt.AlignRight | Qt.AlignVCenter, elide=True)


class Tabs(QWidget):
    """Вкладки значком и словом; черта под выбранной переезжает."""
    picked = Signal(int)

    def __init__(self, items):
        super().__init__()
        self.items, self.now, self.hot, self.at = list(items), 0, None, 0.0
        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.slide = glide(self, self.move_mark, 220)

    def cells(self):
        metrics = QFontMetricsF(face(12.5, 700))
        out, x = [], 0.0
        for name, _ in self.items:
            wide = metrics.horizontalAdvance(name) + 24
            out.append(QRectF(x, 0, wide, 34))
            x += wide + 18
        return out

    def move_mark(self, value):
        self.at = float(value)
        self.update()

    def select(self, index):
        self.slide.stop()
        if reduced_motion():
            self.move_mark(index)
        else:
            self.slide.setStartValue(self.at)
            self.slide.setEndValue(float(index))
            self.slide.start()
        self.now = index
        self.picked.emit(index)
        self.update()

    def hit(self, at):
        return next((n for n, box in enumerate(self.cells()) if box.adjusted(-6, 0, 6, 0).contains(at)), None)

    def mouseMoveEvent(self, event):
        self.hot = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if self.hot is not None else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        index = self.hit(event.position())
        if index is not None and index != self.now:
            self.select(index)

    def paintEvent(self, _):
        p = painter(self)
        cells = self.cells()
        p.fillRect(QRectF(0, 33, self.width(), 1), QColor(T["line"]))
        for n, ((name, icon), box) in enumerate(zip(self.items, cells)):
            ink = T["fg" if n in (self.now, self.hot) else "mu"]
            art.sign(p, icon, QRectF(box.left(), 9, 15, 15), ink, 1.9)
            text(p, box.adjusted(22, 0, 8, -2), name, 12.5, ink, 700, align=LEFT)
        low = int(self.at)
        a, b, k = cells[low], cells[min(low + 1, len(cells) - 1)], self.at - low
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(a.left() + (b.left() - a.left()) * k, 31, a.width() + (b.width() - a.width()) * k, 3), 1.5, 1.5)


class Pick(QWidget):
    """Выпадающий список: выбранное и стрелка. options: [(ключ, слово, пояснение)]."""
    picked = Signal(object)

    def __init__(self, options, now):
        super().__init__()
        self.options, self.now, self.open = [tuple(o) + ("",) * (3 - len(o)) for o in options], now, None
        self.setFixedHeight(30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def offer(self, options, now):
        self.options, self.now = [tuple(o) + ("",) * (3 - len(o)) for o in options], now
        self.update()

    def word(self):
        return next((word for key, word, _ in self.options if key == self.now), "")

    def choose(self, key):
        self.now = key
        self.update()
        self.picked.emit(key)

    def unfold(self):
        dialog = self.parentWidget()
        while dialog is not None and not isinstance(dialog, Dialog):
            dialog = dialog.parentWidget()
        if dialog is None:
            return
        again = dialog.drop is not None and dialog.drop.owner is self
        dialog.close_drop()
        if not again:
            dialog.drop = Drop(dialog, self)
            self.open = dialog.drop
            self.update()

    def mousePressEvent(self, _):
        self.unfold()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Down):
            return self.unfold()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        live = self.open is not None or self.underMouse() or self.hasFocus()
        p.setPen(QPen(QColor(T["mu" if live else "line"]), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(box, radius(7), radius(7))
        named(p, QRectF(11, 0, self.width() - 38, self.height()), self.word(), 700)
        p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y, up = self.width() - 17, self.height() / 2, -1 if self.open is not None else 1
        p.drawPolyline([QPointF(x - 4, y - 2 * up), QPointF(x, y + 2 * up), QPointF(x + 4, y - 2 * up)])


class Drop(QWidget):
    """Раскрытый список поверх окна: выезжает из-под поля, выбранное с галочкой."""

    def __init__(self, dialog, owner):
        super().__init__(dialog)
        self.owner, self.hot, self.seen = owner, None, 0.0
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        notes = QFontMetricsF(face(11, 500))
        need = max(span_of(w) + (notes.horizontalAdvance(n) + 24 if n else 0) for _, w, n in owner.options) + 52
        wide, high = round(max(owner.width(), need)), len(owner.options) * 30 + 8
        at = owner.mapTo(dialog, owner.rect().bottomLeft())
        top = at.y() + 5
        if top + high > dialog.height() - 8:
            top = max(8, at.y() - owner.height() - high - 4)
        self.place = QRect(min(at.x(), dialog.width() - wide - 8), top, wide, high)
        self.run = glide(self, self.came, 150)
        self.setGeometry(self.place)
        self.show()
        self.raise_()
        if reduced_motion():
            self.came(1.0)
        else:
            self.run.setStartValue(0.0)
            self.run.setEndValue(1.0)
            self.run.start()

    def came(self, value):
        self.seen = float(value)
        self.setGeometry(self.place.translated(0, round(-6 * (1 - self.seen))))
        self.update()

    def index(self, at):
        n = int((at.y() - 4) // 30)
        return n if 0 <= n < len(self.owner.options) and self.rect().contains(at.toPoint()) else None

    def mouseMoveEvent(self, event):
        self.hot = self.index(event.position())
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        n = self.index(event.position())
        if n is not None:
            owner, key = self.owner, self.owner.options[n][0]
            self.parentWidget().close_drop()
            owner.choose(key)

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.seen)
        p.setPen(QPen(QColor(T["line"]).lighter(130), 1))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius(9), radius(9))
        for n, (key, word, note) in enumerate(self.owner.options):
            box = QRectF(4, 4 + n * 30, self.width() - 8, 30)
            if n == self.hot:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["line"]).lighter(130))
                p.drawRoundedRect(box, radius(6), radius(6))
            if key == self.owner.now:
                p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(13, box.top() + 15), QPointF(17, box.top() + 19), QPointF(24, box.top() + 11)])
            named(p, box.adjusted(30, 0, -8, 0), word, 600)
            text(p, box.adjusted(30, 0, -10, 0), note, 11, T["mu"], 500, align=Qt.AlignRight | Qt.AlignVCenter)


class Dialog(QWidget):
    """Затемнение на всю страницу и карточка посередине. Щелчок мимо или Esc закрывают.

    Наследник наполняет self.left, self.right и self.foot, задаёт TITLE и ICON; Enter зовёт accept()."""
    TITLE, ICON, SIZE = "", "cut:export", (780, 520)

    def __init__(self, page):
        super().__init__(page)
        self.page, self.show_at, self.leaving, self.drop = page, 0.0, False, None
        self.setFocusPolicy(Qt.StrongFocus)
        self.card = QWidget(self)
        outer = QVBoxLayout(self.card)
        outer.setContentsMargins(20, 52, 20, 14)
        outer.setSpacing(14)
        middle = QHBoxLayout()
        middle.setSpacing(20)
        self.side = QWidget()
        self.left = QVBoxLayout(self.side)
        self.left.setContentsMargins(0, 0, 0, 0)
        self.left.setSpacing(6)
        body = QWidget()
        self.right = QVBoxLayout(body)
        self.right.setContentsMargins(0, 0, 0, 0)
        self.right.setSpacing(6)
        middle.addWidget(self.side)
        middle.addWidget(body, 1)
        outer.addLayout(middle, 1)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(8)
        outer.addLayout(self.foot)
        self.fade = glide(self, self.came, 190)
        page.installEventFilter(self)                   # растут вместе со страницей и на стартовом экране

    def eventFilter(self, watched, event):
        if watched is self.page and event.type() == QEvent.Resize:
            self.setGeometry(self.page.rect())
        return False

    def open(self):
        self.setGeometry(self.page.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.run(1.0)

    def run(self, to):
        self.fade.stop()
        if reduced_motion():
            return self.came(to)
        self.fade.setStartValue(self.show_at)
        self.fade.setEndValue(float(to))
        self.fade.start()

    def came(self, value):
        self.show_at = float(value)
        self.lay()
        self.update()
        if self.leaving and self.show_at <= 0:
            self.hide()
            self.deleteLater()

    def close_drop(self):
        if self.drop is not None:
            self.drop.owner.open = None
            self.drop.owner.update()
            self.drop.hide()
            self.drop.deleteLater()
            self.drop = None

    def leave(self):
        if self.leaving:
            return
        self.leaving = True
        self.close_drop()
        if self.page.sheet is self:
            self.page.sheet = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.card.setEnabled(False)
        self.run(0.0)

    def lay(self):
        if not hasattr(self, "fade"):                   # размер могут прислать раньше, чем окно собрано
            return
        wide, high = min(self.SIZE[0], self.width() - 32), min(self.SIZE[1], self.height() - 20)
        self.side.setFixedWidth(200 if wide < 660 else 236)
        self.card.setGeometry((self.width() - wide) // 2, (self.height() - high) // 2 + round(14 * (1 - self.show_at)), wide, high)
        self.card.setVisible(self.show_at > .35)

    def resizeEvent(self, _):
        self.close_drop()
        self.lay()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.show_at)
        p.fillRect(self.rect(), QColor(0, 0, 0, 165))
        box = QRectF(self.card.geometry())
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, radius(14), radius(14))
        art.sign(p, self.ICON, QRectF(box.left() + 20, box.top() + 18, 18, 18), T["fg"], 2)
        text(p, QRectF(box.left() + 46, box.top() + 12, 300, 30), self.TITLE, 16, T["fg"], 800, True, LEFT)
        p.fillRect(QRectF(box.left() + 1, box.bottom() - 58, box.width() - 2, 1), QColor(T["line"]))

    def mousePressEvent(self, event):
        if self.drop is not None:
            return self.close_drop()
        if not self.card.geometry().contains(event.position().toPoint()):
            self.leave()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.close_drop() if self.drop is not None else self.leave()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.accept()


strict(Label, Table, Tabs, Pick, Drop, Dialog)
