"""Меню моделей из чипа в поле: колонка «Ум». Заменяет старую шторку с каталогом.

Интерфейс как у прежней шторки (open_for, build, sync, hide, kind), чтобы страница не менялась."""
from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..parts import font
from ..voiceparts import badge, cool, pick
from ..widgets import T
from . import lens

TITLES = {"text": "Ум"}          # рисования больше нет: одна колонка
GLYPHS = {"text": "letters"}
COLUMN = 392      # ширина колонки
GAP = 12
WIDE = 2 * COLUMN + GAP + 24
HIGH = 72         # строка модели: название и две строки состояния


class PopRow(QWidget):
    """Одна модель: иллюстрация, название, строка состояния и кнопки справа."""

    def __init__(self, pop, kind, row):
        super().__init__()
        self.pop, self.kind, self.row = pop, kind, row
        self.state, self.sign = {}, None
        self.setFixedHeight(HIGH)
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(64, 0, 12, 0)
        self.line.setSpacing(6)
        self.line.addStretch()
        self.buttons = []

    def put(self, state):
        sign = (state["busy"], state["have"], state["chosen"], bool(state["partial"]), state["mark"],
                state.get("queued", False))
        self.state = state
        if sign != self.sign:
            self.sign = sign
            self.rebuild(state)
        self.update()

    def rebuild(self, state):
        for widget in self.buttons:
            widget.hide()
            widget.deleteLater()
        self.buttons = []
        key, page = self.row["key"], self.pop.page

        def add(text, kind, slot):
            button = lens.capsule(text, kind, slot)
            self.line.addWidget(button)
            self.buttons.append(button)

        if state["busy"]:
            add("Стоп", "soft", lambda: page.act(key))
            return
        if state.get("queued"):
            add("Убрать из очереди", "soft", lambda: page.act(key))
            return
        if state["mark"] == "update" and state["have"]:
            add("Обновить", "soft", lambda: page.update_model(key))
        if state["have"] or state["partial"]:
            add("Удалить", "", lambda: page.remove_model(key))
        if state["have"] and state["chosen"]:
            return
        gone = state["mark"] == "gone" and not state["have"]
        label = "Выбрать" if state["have"] else "Продолжить" if state["partial"] else "Скачать"
        add(label, "go", lambda: page.act(key))
        if gone:
            self.buttons[-1].setEnabled(False)

    def note(self):
        s = self.state
        if s.get("busy"):
            return f"{s['caption'] or 'Скачиваю'} · {int(s['share'] * 100)}%"
        if s.get("queued"):
            return f"В очереди: скачаю следом · {self.row['weight']}"
        best = "Рекомендуем" if s.get("best") else ""
        if s.get("have"):
            done = "Выбрана, работает без интернета" if s.get("chosen") else "Скачана"
            return " · ".join(w for w in (best, done) if w)
        words = [best, self.row["weight"]]
        if s.get("fit"):
            words.append(s["fit"])
        return " · ".join(w for w in words if w)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        on = self.state.get("have") and self.state.get("chosen")
        p.setPen(pick() if on else Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(box, 20, 20)
        p.drawImage(QRectF(9, (HIGH - 46) / 2, 46, 46), badge(GLYPHS[self.kind]))
        p.setFont(font(13, True))
        p.setPen(QColor(T["fg"]))
        right = 12 + sum(b.width() + 6 for b in self.buttons)
        wide = self.width() - 66 - right
        title = p.fontMetrics().elidedText(self.row["name"], Qt.ElideRight, int(wide))
        p.drawText(QRectF(66, 9, wide, 18), Qt.AlignLeft | Qt.AlignVCenter, title)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(66, 29, wide, 32), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   self.note())
        if self.state.get("busy"):
            bar = QRectF(66, self.height() - 11, min(wide, 170), 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(4, bar.width() * self.state["share"]), 4), 2, 2)
        p.end()


class ModelPop(QWidget):
    """Прозрачный слой во всю страницу; само меню стоит над чипом модели."""
    kind = "text"

    def __init__(self, page):
        super().__init__(page)
        self.page, self.rows, self.narrow = page, [], False
        self.body = QFrame(self)
        self.body.setObjectName("pop")
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(12, 12, 12, 10)
        self.grid.setHorizontalSpacing(GAP)
        self.grid.setVerticalSpacing(8)
        self.heads, self.columns = {}, {}
        for kind, title in TITLES.items():
            head = QLabel(title, self.body)
            head.setFixedHeight(18)
            head.setStyleSheet(f"color:{T['fg']}; font-size:13px; font-weight:800; padding-left:4px;")
            self.heads[kind] = head
        self.hint = QLabel("Всё работает на этом компьютере, без интернета после скачивания")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color:{T['mu']}; font-size:11px;")
        self.tick = QTimer(self)   # шторка чата ещё выезжает: следуем за плашкой
        self.tick.setInterval(50)
        self.tick.timeout.connect(self.place)
        self.hide()

    def open_for(self, kind="text"):
        self.show()
        self.raise_()
        self.tick.start()
        self.build()
        QTimer.singleShot(0, self.place)
        QTimer.singleShot(80, self.place)

    def build(self):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = []
        while self.grid.count():
            self.grid.takeAt(0)
        wide = self.dock_width()
        self.narrow = wide < WIDE   # в узкой панели колонки встают друг под друга
        line = 0
        for spot, kind in enumerate(TITLES):
            column = QVBoxLayout()
            column.setSpacing(8)
            self.heads[kind].setStyleSheet(
                f"color:{T['fg']}; font-size:13px; font-weight:800; padding-left:4px;")
            column.addWidget(self.heads[kind])
            self.columns[kind] = []
            for item in self.page.rows(kind):
                if item.get("group"):
                    continue
                row = PopRow(self, kind, item)
                column.addWidget(row)
                self.rows.append(row)
                self.columns[kind].append(row)
            column.addStretch()
            self.grid.addLayout(column, spot if self.narrow else 0, 0 if self.narrow else spot)
            line = spot if self.narrow else 0
        self.grid.addWidget(self.hint, line + 1, 0, 1, 1 if self.narrow else len(TITLES))
        self.body.setFixedWidth(wide)
        self.sync()
        self.place()

    def dock_width(self):
        """Окно моделей шириной с нижнюю панель LOVI AI."""
        dock = getattr(self.page, "dock", None)
        wide = dock.width() if dock is not None and dock.width() > 100 else WIDE
        return max(COLUMN + 24, min(wide, self.width() - 16))

    def sync(self):
        if not self.isVisible():
            return
        for row in self.rows:
            row.put(self.page.state(row.row["key"]))
        self.place()

    def place(self):
        dock = self.page.dock
        top = dock.mapTo(self.page, QPoint(0, 0)) - self.pos()
        wide = self.body.width()
        tall = [18 + (HIGH + 8) * len(rows) for rows in self.columns.values()]
        inside = sum(tall) + 8 if self.narrow else max(tall, default=0)
        high = 12 + 10 + inside + 8 + self.hint.heightForWidth(wide - 24)
        self.body.setFixedHeight(high)
        x = max(8, min(top.x(), self.width() - wide - 8))   # ровно над нижней панелью
        self.body.move(x, max(8, top.y() - high - 10))
        self.update()

    def resizeEvent(self, _):
        if not self.rows:
            return
        if self.body.width() != self.dock_width():
            self.build()
        else:
            self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.body.geometry()).adjusted(.5, .5, -.5, -.5)
        for grow, alpha in ((14, 6), (9, 8), (5, 10)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(29, 20, 10, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 26 + grow, 26 + grow)
        p.setPen(QPen(QColor(T["fg"]).lighter(100), 0))
        p.setPen(QPen(lens.tint("fg", .12), 1))
        p.setBrush(QColor(0, 0, 0) if lens.dark() else QColor(T["card"]))   # как нижняя панель
        p.drawRoundedRect(box, 26, 26)
        p.end()

    def mousePressEvent(self, event):
        if not self.body.geometry().contains(event.position().toPoint()):
            self.hide()

    def hideEvent(self, _):
        self.tick.stop()
