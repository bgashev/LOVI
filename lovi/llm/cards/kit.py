"""Общие детали живых плашек: стекло, шапка со значком, капсулы действий, ползунок «Стекло»,
фоновые задачи."""
import threading

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)
from shiboken6 import isValid

from ... import toolwork
from ...showcase import glass_lens
from ...voiceparts import cool
from ...widgets import T, animate, reduced_motion
from .. import glasscard, lens

WIDE = glasscard.WIDE
_running = set()


def dark():
    return QColor(T["bg"]).lightness() < 128


def inner():
    """Заливка «колодцев» внутри карточки."""
    return QColor(255, 255, 255, 14 if dark() else 165)


def mmss(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


class _Job(QObject):
    done = Signal(object, str)


def background(owner, job, done):
    """job(cancelled) в потоке, done(итог, причина) в окне. Убрали карточку — работу бросаем."""
    stop = threading.Event()
    holder = _Job()
    _running.add(holder)

    def finished(result, error):
        _running.discard(holder)
        if isValid(owner) and not stop.is_set():
            done(result, error)

    holder.done.connect(finished)
    owner.destroyed.connect(lambda *_: stop.set())

    def work():
        result, error = None, ""
        try:
            result = job(stop.is_set)
        except toolwork.Cancelled:
            stop.set()
        except toolwork.Failed as problem:
            error = str(problem)
        except Exception as problem:   # карточка не должна ронять программу
            error = str(problem)[:120] or "не получилось"
        try:
            holder.done.emit(result, error)
        except RuntimeError:           # программу уже закрывают
            pass

    threading.Thread(target=work, daemon=True).start()
    return stop


def every(owner, ms, slot):
    timer = QTimer(owner)
    timer.timeout.connect(slot)
    timer.start(ms)
    return timer


class Glyph(lens.Round):
    """Кнопка-значок карточки. Включённая и главная — «чернила», без цветных кругов."""

    def __init__(self, icon, tip, slot=None, size=30, main=False):
        super().__init__(icon, tip, slot, size)
        if main:
            self.on = True

    def paintEvent(self, event):
        if not self.isEnabled():
            p = QPainter(self)
            p.setOpacity(.35)
            lens.draw(p, self.icon_name, QRectF(self.rect()).center(), 17, T["fg"])
            return
        super().paintEvent(event)


class Group(QWidget):
    """Действия на одной общей подложке (капсула)."""

    def __init__(self, *items):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(3)
        for item in items:
            row.addWidget(item, 0, Qt.AlignVCenter)

    def add(self, item):
        self.layout().addWidget(item, 0, Qt.AlignVCenter)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


class Pick(QAbstractButton):
    """Половинка переключателя: выбранная — тёмная таблетка."""

    def __init__(self, icon, text):
        super().__init__()
        self.icon_name = icon
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedSize(QFontMetrics(lens.font(12, True)).horizontalAdvance(text) + 44, 30)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(box, 15, 15)
        ink = QColor(T["bg"] if self.isChecked() else T["fg"] if self.underMouse() else T["mu"])
        lens.draw(p, self.icon_name, QPointF(19, 15), 14, ink, 2)
        p.setPen(ink)
        p.setFont(lens.font(12, True))
        p.drawText(box.adjusted(30, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Switch(Group):
    """2–4 варианта на одной подложке, по размеру слов (не на всю ширину)."""

    picked = Signal(str)

    def __init__(self, options, current):
        self.keys = {}
        items = []
        for key, icon, text in options:
            item = Pick(icon, text)
            item.setChecked(key == current)
            item.clicked.connect(lambda _=False, k=key: self.pick(k))
            self.keys[key] = item
            items.append(item)
        super().__init__(*items)
        self.current = current

    def pick(self, key):
        self.current = key
        for name, item in self.keys.items():
            item.setChecked(name == key)
            item.update()
        self.picked.emit(key)


class Slide(QWidget):
    """Ползунок «Стекло»: тонкая дорожка и матовая линза."""

    moved = Signal(int)

    def __init__(self, low, high, value, name="", wide=0):
        super().__init__()
        self.low, self.high, self.value = low, high, value
        self.setFixedHeight(24)
        self.setMaximumWidth(240)
        if wide:
            self.setFixedWidth(wide)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name)

    def set(self, value, tell=False):
        value = max(self.low, min(self.high, int(value)))
        changed, self.value = value != self.value, value
        self.update()
        if tell and changed:
            self.moved.emit(value)

    def at(self, x):
        share = (x - 15) / max(1, self.width() - 30)
        self.set(round(self.low + share * (self.high - self.low)), True)

    def mousePressEvent(self, event):
        self.at(event.position().x())

    def mouseMoveEvent(self, event):
        self.at(event.position().x())

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step is None:
            return super().keyPressEvent(event)
        self.set(self.value + step * max(1, (self.high - self.low) // 40), True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        share = (self.value - self.low) / max(1, self.high - self.low)
        x = 15 + share * (self.width() - 30)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(2, 9, self.width() - 4, 6), 3, 3)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(2, 9, max(6.0, x - 2), 6), 3, 3)
        glass_lens(p, QRectF(x - 13, 4, 26, 16), 8)


class FileName(QWidget):
    """Имя файла: начало обрезается многоточием, а хвост («— минус.mp3» или расширение) виден всегда."""

    def __init__(self, name, size=13):
        super().__init__()
        self.name, self.size = name, size
        self.setFixedHeight(size + 7)
        self.setMinimumWidth(40)
        self.setToolTip(name)

    def parts(self):
        cut = self.name.rfind(" — ")
        if cut > 0:
            return self.name[:cut], self.name[cut:]
        stem, dot, ext = self.name.rpartition(".")
        return (stem, dot + ext) if dot and len(ext) <= 5 else (self.name, "")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(lens.font(self.size, True))
        p.setPen(QColor(T["fg"]))
        metrics = p.fontMetrics()
        stem, tail = self.parts()
        tail_w = metrics.horizontalAdvance(tail)
        room = max(12, self.width() - tail_w)
        shown = metrics.elidedText(stem, Qt.ElideRight, room)
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, shown + tail)


class Elide(QLabel):
    """Подпись в одну строку с многоточием, ширину берёт какую дали."""

    def __init__(self, text="", size=13, bold=False, muted=False, head=False):
        super().__init__()
        self.full, self.size, self.bold, self.muted, self.head = text, size, bold, muted, head
        self.setFixedHeight(size + 7)
        self.setMinimumWidth(20)

    def put(self, text):
        self.full = text
        self.setToolTip(text)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        font = lens.font(self.size, self.bold)
        if self.head:
            from ... import typeface
            font.setFamilies([typeface.DISPLAY, *font.families()])
        p.setFont(font)
        p.setPen(QColor(T["mu" if self.muted else "fg"]))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.full, Qt.ElideRight, self.width()))


class Tile(QWidget):
    """Матовая плитка со значком инструмента."""

    def __init__(self, icon):
        super().__init__()
        self.icon_name = icon
        self.setFixedSize(40, 40)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(255, 255, 255, 34 if dark() else 230), 1))
        p.setBrush(inner())
        p.drawRoundedRect(box, 13, 13)
        lens.draw(p, self.icon_name, box.center(), 20, T["ac"], 1.8)


class Saved(QWidget):
    """Итог сохранения, который нельзя не заметить: галочка, «Готово, сохранено», что и куда."""

    def __init__(self, reveal):
        super().__init__()
        self.setFixedHeight(50)
        self.head, self.under, self.bad, self.grown = "", "", False, 1.0
        self.folder_key = Glyph("folder", "Показать в папке", reveal)
        line = QHBoxLayout(self)
        line.setContentsMargins(48, 0, 10, 0)
        line.addStretch()
        line.addWidget(self.folder_key)
        self.hide()

    def tell(self, head, under, bad=False, fresh=True):
        self.head, self.under, self.bad = head, under, bad
        self.folder_key.setVisible(not bad)
        self.setAccessibleName(f"{head}. {under}")
        self.setToolTip(under)
        self.show()
        if fresh:
            self.flash()
        else:
            self.grown = 1.0
            self.update()

    def flash(self):
        """Галочка выпрыгивает заново: «да, уже сохранено»."""
        self.grown = 1.0 if reduced_motion() else 0.0
        if not self.grown:
            animate(self, 0.0, 1.0, 460, self.grow, QEasingCurve.OutBack)
        self.update()
        QTimer.singleShot(0, self, self.reveal_self)    # после раскладки: плашка могла уйти за край

    def reveal_self(self):
        up = self.parentWidget()
        while up is not None and not isinstance(up, QScrollArea):
            up = up.parentWidget()
        if up is not None:
            up.ensureWidgetVisible(self, 0, 24)

    def grow(self, value):
        self.grown = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        tone = QColor(T["bad" if self.bad else "ok"])
        fill, edge = QColor(tone), QColor(tone)
        fill.setAlpha(34 + round(50 * max(0.0, 1 - self.grown)))
        edge.setAlpha(120)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 15, 15)
        centre = QPointF(25, self.height() / 2)
        size = 13 * max(0.0, .4 + .6 * self.grown)
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        p.drawEllipse(centre, size, size)
        lens.draw(p, "close" if self.bad else "check", centre, size * 1.25, QColor("#ffffff"), 2.6)
        wide = self.width() - 48 - 48
        for text, top, font, colour in ((self.head, 7, lens.font(13, True), T["fg"]),
                                        (self.under, 26, lens.font(11, False), T["mu"])):
            p.setFont(font)
            p.setPen(QColor(colour))
            p.drawText(QRectF(48, top, wide, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.ElideMiddle, wide))


class Card(QWidget):
    """Стеклянная карточка: шапка (значок, название, подпись, действия) и тело в self.body."""

    def __init__(self, icon, title, sub=""):
        super().__init__()
        self.setFixedWidth(WIDE)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 16, 16, 16)
        self.body.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(11)
        self.tile = Tile(icon)
        head.addWidget(self.tile)
        names = self.names = QVBoxLayout()
        names.setSpacing(0)
        self.title = Elide(title, 14, True, head=True)
        self.sub = Elide(sub, 11, muted=True)
        names.addWidget(self.title)
        names.addWidget(self.sub)
        head.addLayout(names, 1)
        self.head = head
        self.body.addLayout(head)

    def actions(self, *items):
        group = Group(*items)
        self.head.addWidget(group, 0, Qt.AlignVCenter)
        return group

    def row(self, *items):
        """Строка тела: None — растяжка."""
        row = QHBoxLayout()
        row.setSpacing(8)
        for item in items:
            row.addStretch() if item is None else row.addWidget(item, 0, Qt.AlignVCenter)
        self.body.addLayout(row)
        return row

    def paintEvent(self, _):
        p = QPainter(self)
        glasscard.frame(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))
