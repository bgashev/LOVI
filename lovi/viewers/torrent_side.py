"""Подробности загрузки: карта кусочков, файлы с важностью и просмотром, участники, сведения.
Здесь же полоска «в буфере magnet» и плашка «Вернуть»."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPen
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..loader import card
from ..parts import font
from ..screenrec.keys import Key, ModeSwitch
from ..screenrec.tiles import icon as draw
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, label, reduced_motion
from . import kind_of
from .archive import weight
from .sheet import pill, scrollbar
from .torrent_list import LEFT, RIGHT, clear, mix


class Pieces(QWidget):
    """Какие кусочки уже есть: светлее — меньше, ярче — больше."""

    def __init__(self):
        super().__init__()
        self.cells, self.now = [], []
        self.setFixedHeight(16)
        self.setAccessibleName("Скачанные части")
        self.setToolTip("Скачанные части загрузки")

    def put(self, cells):
        if cells != self.cells:
            self.cells = cells
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(0, 4, self.width(), 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(box, 4, 4)
        if not self.cells:
            return
        from PySide6.QtGui import QPainterPath
        clip = QPainterPath()
        clip.addRoundedRect(box, 4, 4)
        p.setClipPath(clip)
        wide = box.width() / len(self.cells)
        whole = all(c >= 1 for c in self.cells)
        for n, share in enumerate(self.cells):
            if share:
                p.fillRect(QRectF(n * wide, box.top(), wide + .6, box.height()), clear(T["ok"] if whole else T["ac"], .25 + .75 * share))


class Files(QWidget):
    """Файлы: галочка — качать или нет, стрелка — сначала этот, треугольник — смотреть, пока качается."""
    HIGH = 50
    ranked = Signal(int, int)       # номер файла, важность
    watch = Signal(int)
    opened = Signal(str)

    def __init__(self):
        super().__init__()
        self.rows, self.over, self.part, self.waiting = [], -1, "", {}
        self.tip_lift = 0
        self.spot = QRectF()
        self.setMouseTracking(True)
        self.setAccessibleName("Файлы загрузки")

    def put(self, rows, waiting):
        """rows — [(имя, путь, размер, скачано, важность, номер)]; waiting — {номер: готовность к просмотру}."""
        if (rows, waiting) != (self.rows, self.waiting):
            self.rows, self.waiting = rows, dict(waiting)
            self.setFixedHeight(max(40, len(rows) * self.HIGH + 4))
            self.update()

    def spots(self, n):
        """Где галочка, «сначала» и «смотреть»."""
        y, w = n * self.HIGH, self.width()
        return {"box": QRectF(2, y + 14, 22, 22), "first": QRectF(w - 66, y + 10, 30, 30), "watch": QRectF(w - 34, y + 10, 30, 30)}

    def has(self, part, row):
        name, _, size, done, rank, _ = row
        if part == "watch":
            return kind_of(name) == "player" or done >= size
        return part == "box" or rank > 0 and done < size

    def hit(self, at):
        n = int(at.y() // self.HIGH)
        if not 0 <= n < len(self.rows):
            return -1, ""
        return n, next((k for k, box in self.spots(n).items() if box.adjusted(-3, -4, 3, 4).contains(at) and self.has(k, self.rows[n])), "")

    def tip_rect(self):
        return self.spot.toRect()

    def mouseMoveEvent(self, event):
        found = self.hit(event.position())
        if found == (self.over, self.part):
            return
        self.over, self.part = found
        row = self.rows[self.over] if self.over >= 0 else None
        tips = {"box": "Не качать" if row and row[4] else "Качать", "first": "Обычная очередь" if row and row[4] >= 7 else "Сначала этот файл",
                "watch": "Открыть" if row and row[3] >= row[2] else "Смотреть, пока качается"}
        self.setToolTip(tips.get(self.part, row[0] if row else ""))
        self.spot = self.spots(self.over).get(self.part, QRectF(0, self.over * self.HIGH, self.width(), self.HIGH)) if row else QRectF()
        self.tip_lift = self.height() - round(self.spot.bottom())
        self.setCursor(Qt.PointingHandCursor if self.part else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over, self.part = -1, ""
        self.update()

    def mouseReleaseEvent(self, event):
        n, part = self.hit(event.position())
        if n < 0 or event.button() != Qt.LeftButton:
            return
        _, path, size, done, rank, index = self.rows[n]
        if part == "box":
            self.ranked.emit(index, 0 if rank else 4)
        elif part == "first":
            self.ranked.emit(index, 4 if rank >= 7 else 7)
        elif part == "watch":
            self.opened.emit(path) if done >= size else self.watch.emit(index)

    def mouseDoubleClickEvent(self, event):
        n, part = self.hit(event.position())
        if n >= 0 and not part:
            self.opened.emit(self.rows[n][1])

    def paintEvent(self, event):
        p, seen = painter(self), event.rect()
        if not self.rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            return p.drawText(QRectF(self.rect()), Qt.AlignCenter, "Список файлов ещё не пришёл")
        for n in range(max(0, seen.top() // self.HIGH), min(len(self.rows), seen.bottom() // self.HIGH + 1)):
            name, _, size, done, rank, index = self.rows[n]
            y, spots, full = n * self.HIGH, self.spots(n), done >= size
            tick = spots["box"]
            p.setPen(Qt.NoPen if rank else QPen(QColor(T["mu"]), 1.6))
            p.setBrush(QColor(T["ok"] if full else T["ac"]) if rank else Qt.NoBrush)
            p.drawRoundedRect(tick.adjusted(1.5, 1.5, -1.5, -1.5), 6.5, 6.5)
            if rank:
                draw(p, "check", tick.center(), "#FFFFFF" if QColor(T["ac"]).lightness() < 190 else "#1C0E0A", 15)
            hot = self.over == n
            playable = self.has("watch", self.rows[n]) and (hot or index in self.waiting)
            first = self.has("first", self.rows[n]) and (hot or rank >= 7)
            room = self.width() - 34 - (70 if first and hot or first and not playable and rank >= 7 else 38 if playable or first else 4)
            p.setPen(QColor(T["fg" if rank else "mu"]))
            p.setFont(font(12))
            p.drawText(QRectF(34, y + 7, room, 18), LEFT, p.fontMetrics().elidedText(name, Qt.ElideMiddle, int(room)))
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            line = weight(size) if full or not rank and not done else f"{done * 100 // max(1, size)}%  ·  {weight(size)}"
            if index in self.waiting:
                line = f"Готовлю к просмотру  ·  {self.waiting[index] * 100:.0f}%"
            elif rank >= 7 and not full:
                line = "Сначала этот  ·  " + line
            elif not rank and not full:
                line = "Не качаю  ·  " + line
            p.drawText(QRectF(34, y + 24, room, 16), LEFT, p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
            if rank and not full and done:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(QRectF(34, y + 43, self.width() - 40, 3), 1.5, 1.5)
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(34, y + 43, max(3.0, (self.width() - 40) * done / max(1, size)), 3), 1.5, 1.5)
            for part, sign, show in (("first", "up", first), ("watch", "play" if kind_of(name) == "player" else "right", playable)):
                if show:
                    lit = hot and self.part == part or part == "first" and rank >= 7
                    p.setPen(Qt.NoPen)
                    p.setBrush(mix(T["soft"], T["ac"], .24 if lit else 0))
                    p.drawEllipse(spots[part])
                    draw(p, sign, spots[part].center(), T["ac"] if lit else T["fg"], 16)


class Lines(QWidget):
    """Простые строки «подпись — значение». Нажатие копирует или открывает."""
    HIGH = 44
    pressed = Signal(str)

    def __init__(self, empty=""):
        super().__init__()
        self.rows, self.over, self.empty = [], -1, empty
        self.setMouseTracking(True)

    def put(self, rows):
        """[(заголовок, подпись, справа, что нажато)]"""
        if rows != self.rows:
            self.rows = rows
            self.setFixedHeight(max(60, len(rows) * self.HIGH + 4))
            self.update()

    def mouseMoveEvent(self, event):
        n = int(event.position().y() // self.HIGH)
        n = n if 0 <= n < len(self.rows) and self.rows[n][3] else -1
        if n != self.over:
            self.over = n
            self.setCursor(Qt.PointingHandCursor if n >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def mouseReleaseEvent(self, _):
        if self.over >= 0:
            self.pressed.emit(self.rows[self.over][3])

    def paintEvent(self, event):
        p, seen = painter(self), event.rect()
        if not self.rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            return p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.empty)
        for n in range(max(0, seen.top() // self.HIGH), min(len(self.rows), seen.bottom() // self.HIGH + 1)):
            head, note, right, act = self.rows[n]
            y = n * self.HIGH
            p.setFont(font(11, False))
            tail = p.fontMetrics().horizontalAdvance(right) + 10 if right else 26 if act else 0
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(2, y + 24, self.width() - 4 - tail, 16), LEFT, p.fontMetrics().elidedText(note, Qt.ElideRight, int(self.width() - 4 - tail)))
            if right:
                p.drawText(QRectF(self.width() - tail, y, tail - 2, self.HIGH), RIGHT, right)
            elif act:
                draw(p, "right", QPointF(self.width() - 12, y + self.HIGH / 2), T["ac" if n == self.over else "mu"], 15)
            p.setPen(QColor(T["ac" if n == self.over else "fg"]))
            p.setFont(font(12))
            p.drawText(QRectF(2, y + 6, self.width() - 4 - tail, 18), LEFT, p.fontMetrics().elidedText(head, Qt.ElideMiddle, int(self.width() - 4 - tail)))


class Side(QWidget):
    """Карточка выбранной загрузки. Выезжает и уезжает, а список рядом плавно уступает место."""

    def __init__(self, close):
        super().__init__()
        self.want, self.full = 372, ""
        self.inner = QWidget(self)
        box = QVBoxLayout(self.inner)
        box.setContentsMargins(22, 14, 18, 18)
        box.setSpacing(10)
        head = QHBoxLayout()
        self.title = label("")
        self.title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 15px; font-weight: 800;")
        self.title.setMinimumWidth(40)
        head.addWidget(self.title, 1)
        head.addWidget(Key("close", "Закрыть · Esc", close, wide=32, tall=32))
        box.addLayout(head)
        self.pieces = Pieces()
        box.addWidget(self.pieces)
        self.tab = ModeSwitch((("files", "Файлы"), ("peers", "Участники"), ("info", "Сведения")), marks=False, name="Подробности").fit(36)
        box.addWidget(self.tab, 0, Qt.AlignLeft)
        self.files, self.peers, self.facts = Files(), Lines("Пока никого"), Lines()
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }" + scrollbar())
        self.pages = {"files": self.files, "peers": self.peers, "info": self.facts}
        self.holder = QWidget()
        column = QVBoxLayout(self.holder)
        column.setContentsMargins(0, 0, 6, 0)
        for page in self.pages.values():
            column.addWidget(page)
        column.addStretch()
        self.area.setWidget(self.holder)
        box.addWidget(self.area, 1)
        self.turn("files")
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(280)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(lambda v: self.setFixedWidth(round(v)))
        self.slide.finished.connect(lambda: self.width() < 2 and self.hide())
        self.setFixedWidth(0)
        self.hide()

    def turn(self, key):
        self.tab.select(key)
        for name, page in self.pages.items():
            page.setVisible(name == key)
        self.area.verticalScrollBar().setValue(0)

    def open(self, on):
        """Показать или спрятать."""
        goal = self.want if on else 0
        if self.slide.endValue() == goal and (self.slide.state() == self.slide.State.Running or self.width() == goal):
            return
        if on:
            self.show()
        self.slide.stop()
        self.slide.setStartValue(float(self.width()))
        self.slide.setEndValue(float(goal))
        if reduced_motion() or not self.window().isVisible():
            self.setFixedWidth(goal)
            self.setVisible(on)
        else:
            self.slide.start()

    def fit(self, want):
        if want != self.want:
            self.want = want
            if self.isVisible() and self.slide.state() != self.slide.State.Running and self.slide.endValue():
                self.setFixedWidth(want)
                self.slide.setEndValue(float(want))

    def name(self, text):
        self.full = text
        self.title.setToolTip(text)
        self.title.setText(self.title.fontMetrics().elidedText(text, Qt.ElideMiddle, max(60, self.want - 96)))

    def resizeEvent(self, _):
        self.inner.setGeometry(0, 0, self.want, self.height())     # содержимое не сжимается, а выезжает целиком
        self.name(self.full)

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(0, 0, self.want, self.height()).adjusted(6, 3, -6, -9), 22)


class Offer(QWidget):
    """«В буфере magnet-ссылка»: одна строка, которая разворачивается сверху списка."""
    HIGH = 60

    def __init__(self, take, drop):
        super().__init__()
        self.text = ""
        row = QHBoxLayout(self)
        row.setContentsMargins(64, 0, 18, 6)
        row.addStretch()
        row.addWidget(pill("Добавить", take, "go"))
        row.addWidget(Key("close", "Не нужно", drop, wide=34, tall=34))
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(lambda v: self.setFixedHeight(round(v)))
        self.anim.finished.connect(lambda: self.height() < 2 and self.hide())
        self.setFixedHeight(0)
        self.hide()

    def open(self, on, text=""):
        if on:
            self.text = text
            self.show()
        self.anim.stop()
        self.anim.setStartValue(float(self.height()))
        self.anim.setEndValue(float(self.HIGH if on else 0))
        self.anim.start()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(6, 3 + self.height() - self.HIGH, self.width() - 12, self.HIGH - 9)
        card(p, box, 20)
        spot = QPointF(box.left() + 32, box.center().y())
        p.setPen(Qt.NoPen)
        p.setBrush(clear(T["ac"], .16))
        p.drawEllipse(spot, 17, 17)
        draw(p, "magnet", spot, T["ac"], 18)
        room = box.width() - 60 - 190
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.drawText(QRectF(box.left() + 60, box.top() + 8, room, 18), LEFT, p.fontMetrics().elidedText(self.text, Qt.ElideMiddle, int(room)))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(box.left() + 60, box.top() + 26, room, 16), LEFT, "Ссылка из буфера обмена")


class Undo(QWidget):
    """Плашка над кнопками: «Убрал… Вернуть». Кольцо показывает, сколько ещё можно передумать."""
    HIGH = 54

    def __init__(self, parent, service):
        super().__init__(parent)
        self.service, self.text, self.shown = service, "", 0.0
        row = QHBoxLayout(self)
        row.setContentsMargins(58, 5, 12, 19)
        row.setSpacing(2)
        row.addStretch()
        self.wipe = pill("Стереть и файлы", self.erase)
        self.back = pill("Вернуть", self.undo, "go")
        row.addWidget(self.wipe)
        row.addWidget(self.back)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)
        self.leaving = False
        self.hide()

    def say(self, text, files):
        self.text, self.leaving = text, False
        self.wipe.setVisible(files)
        self.fit()
        self.show()
        self.raise_()
        self.clock.start()

    def fit(self):
        words = QFontMetricsF(font(12)).horizontalAdvance(self.text)
        keys = self.back.minimumWidth() + (self.wipe.minimumWidth() if not self.wipe.isHidden() else 0)
        wide = min(self.parentWidget().width() - 24, round(words + keys + 100))
        self.setFixedSize(wide, self.HIGH + 8)
        self.place()

    def place(self):
        home = self.parentWidget()
        self.move((home.width() - self.width()) // 2, round(home.height() - 146 + 22 * (1 - self.shown)))

    def erase(self):
        self.service.with_files()
        self.say("Файлы уйдут в корзину", False)

    def undo(self):
        self.service.bring_back()
        self.window().refresh()

    def step(self):
        goal = 1.0 if self.service.away else 0.0
        self.shown += (goal - self.shown) * (1.0 if reduced_motion() else .2)
        self.place()
        if not goal and self.shown < .03:
            self.clock.stop()
            self.hide()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(6, 2, self.width() - 12, self.HIGH - 8)
        p.setPen(Qt.NoPen)
        for grow in range(6, -7, -1):       # много тонких слоёв: тень без ступенек
            p.setBrush(QColor(0, 0, 0, 5))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 6, grow, grow + 6), 22 + grow, 22 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(clear(T["fg"], .14), 1.4))
        p.drawRoundedRect(box, 22, 22)
        ring = QRectF(box.left() + 13, box.center().y() - 10, 20, 20)
        p.setPen(QPen(QColor(T["soft"]), 2.6))
        p.drawEllipse(ring)
        share = max(0.0, self.service.bye.remainingTime() / self.service.BACK)
        p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, 90 * 16, round(share * 360 * 16))
        room = self.back.x() - 48 if self.wipe.isHidden() else self.wipe.x() - 48
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.drawText(QRectF(box.left() + 44, box.top(), room, box.height()), LEFT, p.fontMetrics().elidedText(self.text, Qt.ElideMiddle, int(room)))


def when(stamp):
    return time.strftime("%d.%m.%Y в %H:%M", time.localtime(stamp)) if stamp else "—"
