"""Окно моделей LOVI AI. «Обычный» выбор — три-четыре варианта простыми словами: быстрая, на каждый день, умная.
«Расширенный» — таблица всех моделей: ползунок «Быстрее — Умнее» расставляет их по местам.
Внизу — чем хороша выбранная и одна кнопка.

Интерфейс как у прежней шторки (open_for, build, sync, hide, kind), чтобы страница не менялась."""
from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QAbstractButton, QFrame, QScrollArea, QWidget

from .. import voiceparts
from ..parts import font
from ..showcase import glass_lens, sign
from ..toolparts import heading
from ..voiceparts import cool, pick
from ..widgets import T, animate, reduced_motion
from ..smart import halt
from . import catalog, fitness, lens

COLUMN = 392           # уже этого окно не бывает
MOST = 720             # и шире тоже: таблице больше не нужно
WIDE = 640             # уже — ползунок встаёт под заголовок, шкалы прячутся
GAP, SIDE = 8, 14
STEP, TIGHT = 46, 38   # шаг строк: обычный и для невысокого окна
HEAD, BAR, TITLES, FOOT = 56, 40, 28, 62
PLAIN = 64             # строка обычного выбора
BALANCE, FULL = "llm_balance", "llm_models_full"

# --- значки моделей: линии в сетке 24×24 --------------------------------------------------
LINES = {
    "bolt": (((13, 3), (5, 14), (11, 14), (10, 21), (18, 10), (12, 10), (13, 3)),),
    "scale": (((12, 4), (12, 20)), ((7, 20), (17, 20)), ((5, 8), (19, 8)),
              ((5, 8), (2.6, 14), (7.4, 14), (5, 8)), ((19, 8), (16.6, 14), (21.4, 14), (19, 8))),
    "pen": (((4, 20), (8, 19), (19, 8), (16, 5), (5, 16), (4, 20)), ((13.5, 7.5), (16.5, 10.5))),
    "book": (((12, 7), (9, 5.2), (4, 5), (4, 18), (9, 18.2), (12, 20), (15, 18.2), (20, 18), (20, 5),
              (15, 5.2), (12, 7), (12, 20)),),
    "gem": (((6, 4), (18, 4), (22, 10), (12, 21), (2, 10), (6, 4)), ((2, 10), (22, 10))),
    "spark": (((12, 4), (13.8, 9.2), (19, 11), (13.8, 12.8), (12, 18), (10.2, 12.8), (5, 11), (10.2, 9.2),
               (12, 4)),),
}


def mark(p, name, rect, colour, width=1.8):
    """Значок модели; незнакомые имена рисует общий набор программы."""
    name = name.removeprefix("ai_")
    if name not in LINES:
        return sign(p, name, rect, colour, width)
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(rect.width() / 24, rect.height() / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for line in LINES[name]:
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(QPointF(*point))
        p.drawPath(path)
    p.restore()


voiceparts.EXTRA.update({"ai_" + name: mark for name in LINES})


def night():
    return QColor(T["bg"]).lightness() < 128


def wash(alpha, name="ac"):
    tone = QColor(T[name])
    tone.setAlphaF(alpha)
    return tone


def tag(p, x, middle, text):
    """Метка рядом с названием. Возвращает ширину."""
    p.setFont(font(11, True))
    wide = p.fontMetrics().horizontalAdvance(text) + 16
    box = QRectF(x, middle - 9.5, wide, 19)
    p.setPen(Qt.NoPen)
    p.setBrush(wash(.16))
    p.drawRoundedRect(box, 9.5, 9.5)
    ink = QColor(T["ac"])
    p.setPen(ink.lighter(118) if night() else ink.darker(125))   # на светлой заливке буквы читаются
    p.drawText(box, Qt.AlignCenter, text)
    return wide


def calm(widget):
    """Анимации выключены в системе — переставляем сразу."""
    from PySide6.QtWidgets import QApplication
    return not widget.isVisible() or not QApplication.style().styleHint(
        QApplication.style().StyleHint.SH_Widget_Animation_Duration)


class Balance(QWidget):
    """Ползунок «Стекло»: слева быстрее, справа умнее. Полоска мягко тает за линзой."""
    moved = Signal(float)
    KNOB = 58

    def __init__(self, parent, value):
        super().__init__(parent)
        self.value, self.held = value, False
        self.setFixedHeight(BAR)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Быстрее или умнее")

    def knob(self):
        return QRectF(3 + (self.width() - 6 - self.KNOB) * self.value, 3, self.KNOB, self.height() - 6)

    def go(self, value):
        value = max(0.0, min(1.0, value))
        if value != self.value:
            self.value = value
            self.update()
            self.moved.emit(value)

    def follow(self, x):
        self.go((x - 3 - self.KNOB / 2) / max(1, self.width() - 6 - self.KNOB))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.held = True
            self.follow(event.position().x())

    def mouseMoveEvent(self, event):
        if self.held:
            self.follow(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = False

    def wheelEvent(self, event):
        self.go(self.value + (.05 if event.angleDelta().y() > 0 else -.05))
        event.accept()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -.05, Qt.Key_Right: .05}.get(event.key())
        if step is None:
            return super().keyPressEvent(event)
        self.go(self.value + step)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QPainterPath()
        track.addRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
        p.fillPath(track, cool())
        knob = self.knob()
        end = knob.center().x() + 70
        flow = QLinearGradient(0, 0, end, 0)
        flow.setColorAt(0, wash(.05))
        flow.setColorAt(max(.05, 1 - 110 / end), wash(.26))
        flow.setColorAt(1, wash(0))
        p.fillPath(track, flow)
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        metrics, side = p.fontMetrics(), 17
        for text, left in (("Быстрее", True), ("Умнее", False)):
            wide = metrics.horizontalAdvance(text)
            x = side if left else self.width() - side - wide
            space = knob.left() - (x + wide) if left else x - knob.right()
            p.setOpacity(max(0.0, min(1.0, space / 14)))   # линза подошла — слово уходит
            p.drawText(QRectF(x, 0, wide + 2, self.height()), Qt.AlignVCenter, text)
        p.setOpacity(1)
        glass_lens(p, knob, knob.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(knob.center(), 3.7, 3.7)
        if self.hasFocus() and not self.held:
            p.setPen(pick())
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(knob, knob.height() / 2, knob.height() / 2)
        p.end()


class Row(QAbstractButton):
    """Строка списка: переезжает на своё место, когда меняется порядок."""

    def __init__(self, pop, holder, kind, row):
        super().__init__(holder)
        self.pop, self.kind, self.row = pop, kind, row
        self.state, self.top = {}, False
        self.slide = None
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda: pop.pick(row["key"], True))

    def move_to(self, y):
        goal = QPoint(0, y)
        if self.slide and self.slide.state() == QAbstractAnimation.Running:
            if self.slide.endValue() == goal:
                return
            self.slide.stop()
        if self.pos() == goal:
            return
        if calm(self) or self.y() < 0:
            return self.move(goal)
        self.slide = QPropertyAnimation(self, b"pos", self)
        self.slide.setDuration(520)
        self.slide.setEasingCurve(QEasingCurve.OutQuint)
        self.slide.setStartValue(self.pos())
        self.slide.setEndValue(goal)
        self.slide.start()

    def put(self, state, top):
        self.state, self.top = state, top
        self.setAccessibleName(f"{self.row['name']}, {self.note()}, {' '.join(self.right())}")
        self.update()

    def note(self):
        s = self.state
        if s.get("busy"):
            return f"{s['caption'] or 'Качаю'} · {int(s['share'] * 100)}%"
        if s.get("queued"):
            return "В очереди, скачаю следом"
        if s.get("mark") == "update" and s.get("have"):
            return "Вышла новая сборка"
        if s.get("mark") == "gone" and not s.get("have"):
            return "Больше не скачать"
        if not s.get("have") and self.pop.room(self.row["key"]) == "no":
            return "Не хватит памяти"
        return self.pop.words(self.row)[1]

    def right(self):
        tokens = self.pop.speed(self.row["key"])[0]
        have = self.state.get("have")
        size = "скачана" if have else "начата" if self.state.get("partial") else self.row["weight"]
        return (f"{fitness.words(tokens)} сл/с" if tokens else self.row["weight"],
                size if tokens or have else "")

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paint_plain(self, p, box, on, s):
        """Обычный выбор: значок, для чего, одной строкой почему, вес."""
        from ..hotkey import art
        _, sign_, title, line = self.pop.simple[self.row["key"]]
        disc = QRectF(box.x() + 12, box.center().y() - 19, 38, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else wash(.08, "fg"))
        p.drawEllipse(disc)
        art.sign(p, sign_, disc.adjusted(10, 10, -10, -10), T["on"] if on else T["fg"], 2)
        size = f"{int(s['share'] * 100)}%" if s.get("busy") else "в очереди" if s.get("queued") else \
            "скачана" if s.get("have") else "начата" if s.get("partial") else self.row["weight"]
        p.setFont(font(13, True))
        wide = p.fontMetrics().horizontalAdvance(size) + 4
        p.setPen(QColor(T["ac"] if s.get("busy") else T["fg"] if s.get("have") else T["mu"]))
        p.drawText(QRectF(box.right() - 14 - wide, box.y(), wide, box.height()), Qt.AlignRight | Qt.AlignVCenter, size)
        x, room = disc.right() + 13, box.width() - disc.width() - 12 - 13 - 14 - wide - 16
        label = "твоя" if s.get("have") and s.get("chosen") else "советую" if self.top else ""
        p.setFont(font(15, True))
        p.setPen(QColor(T["fg"]))
        long = p.fontMetrics().horizontalAdvance(title)
        p.drawText(QRectF(x, box.center().y() - 21, room, 22), Qt.AlignVCenter, title)
        if label:
            tag(p, x + long + 9, box.center().y() - 10, label)
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        words = self.note() if s.get("busy") or s.get("queued") or s.get("mark") else line
        p.drawText(QRectF(x, box.center().y() + 1, room, 20), Qt.AlignVCenter, p.fontMetrics().elidedText(words, Qt.ElideRight, int(room)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        on, s = self.pop.chosen == self.row["key"], self.state
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        if on:
            p.fillPath(shape, cool())
        elif self.underMouse() or self.hasFocus():
            p.fillPath(shape, wash(.05, "fg"))
        if s.get("busy"):            # ход скачивания заливает саму строку
            p.save()
            p.setClipPath(shape)
            p.fillRect(QRectF(box.x(), box.y(), box.width() * s["share"], box.height()), wash(.22))
            p.restore()
        gone = not s.get("have") and (self.pop.room(self.row["key"]) == "no" or s.get("mark") == "gone")
        p.setOpacity(.42 if gone and not on else 1)
        if self.row["key"] in self.pop.simple:
            self.paint_plain(p, box, on, s)
            return p.end()
        places = self.pop.columns(self.width())
        middle, high = box.center().y(), box.height()
        x, wide = places["name"]
        label = "твоя" if s.get("have") and s.get("chosen") else "советую" if self.top else ""
        p.setFont(font(11, True))
        extra = p.fontMetrics().horizontalAdvance(label) + 24 if label else 0
        p.setFont(font(14, True))
        name = p.fontMetrics().elidedText(self.row["name"], Qt.ElideRight, int(wide - extra))
        long = p.fontMetrics().horizontalAdvance(name)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(x, box.y(), long + 2, high), Qt.AlignVCenter, name)
        if label:
            tag(p, x + long + 9, middle, label)
        x, wide = places["size"]
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        size = "скачана" if s.get("have") else "начата" if s.get("partial") and not s.get("busy") else self.row["weight"]
        p.drawText(QRectF(x, box.y(), wide, high), Qt.AlignVCenter, size)
        bars = dict(fitness.bars(self.row["key"], self.pop.notes()))
        for key, title in (("orders", "Команды"), ("tongue", "Язык")):
            if key in places and title in bars:
                x = places[key][0]
                full = max(1, min(5, round(bars[title] / 20)))
                p.setPen(Qt.NoPen)
                for n in range(5):
                    p.setBrush(QColor(T["ac"] if on else T["fg"]) if n < full else wash(.13, "fg"))
                    p.drawRoundedRect(QRectF(x + n * 17, middle - 2.5, 14, 5), 2.5, 2.5)
        x, wide = places["speed"]
        if s.get("busy"):
            words = f"{int(s['share'] * 100)}%"
        elif s.get("queued"):
            words = "в очереди"
        else:
            words = self.right()[0] if self.pop.speed(self.row["key"])[0] else ""
        p.setFont(font(13, True))
        p.setPen(QColor(T["ac"] if s.get("busy") else T["fg"]))
        p.drawText(QRectF(x, box.y(), wide, high), Qt.AlignRight | Qt.AlignVCenter, words)
        p.end()


class Go(QAbstractButton):
    """Главная кнопка карточки; во время скачивания сама показывает ход."""

    def __init__(self, parent):
        super().__init__(parent)
        self.share, self.quiet = None, False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def set(self, text, share=None, quiet=False, enabled=True):
        self.share, self.quiet = share, quiet
        self.setText(text)
        self.setAccessibleName(text)
        self.setEnabled(enabled and not quiet)
        self.update()

    def need(self):
        """Ширина, при которой словам просторно."""
        return round(QFontMetricsF(font(14, True)).horizontalAdvance(self.text())) + 25 + 2 * 24

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        inset = 1.5 if self.isDown() else .5
        box = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        shape = QPainterPath()
        shape.addRoundedRect(box, box.height() / 2, box.height() / 2)
        hot = self.isEnabled() and (self.underMouse() or self.hasFocus())
        ink = QColor(T["bg"])
        if self.quiet:
            p.fillPath(shape, wash(.06, "fg"))
            ink = QColor(T["mu"])
        elif self.share is not None:
            p.fillPath(shape, QColor(T["fg"]))
            p.setClipPath(shape)
            p.fillRect(QRectF(box.x(), box.y(), box.width() * self.share, box.height()), QColor(T["ac"]))
            p.setClipping(False)
        else:
            p.setOpacity(1 if self.isEnabled() else .4)
            p.fillPath(shape, QColor(T["ac"] if hot else T["fg"]))
            ink = QColor("#ffffff") if hot else ink
        p.setPen(ink)
        p.setFont(font(14, True))
        text = "Остановить" if self.share is not None and hot else self.text()
        from ..hotkey import art
        mark_ = "stop" if text == "Остановить" else "down" if text.startswith(("Скачать", "Продолжить", "Всё равно")) else "ok" if text.startswith("Выбра") else ""
        if mark_:
            wide = p.fontMetrics().horizontalAdvance(text)
            x = box.center().x() - (wide + 25) / 2
            art.sign(p, mark_, QRectF(x, box.center().y() - 8.5, 17, 17), ink, 2.2)
            p.setPen(ink)
            p.drawText(QRectF(x + 25, box.y(), wide + 6, box.height()), Qt.AlignVCenter, text)
        else:
            p.drawText(box, Qt.AlignCenter, text)
        p.end()


class Titles(QWidget):
    """Подписи столбцов: нажатие сортирует, ползунок возвращает свой порядок."""
    NAMES = (("name", "Модель"), ("size", "Размер"), ("orders", "Команды"), ("tongue", "Тексты"), ("speed", "Скорость"))

    def __init__(self, pop, parent):
        super().__init__(parent)
        self.pop, self.hot = pop, ""
        self.setMouseTracking(True)

    def hit(self, x):
        for key, _ in self.NAMES[1:]:
            left, wide = self.pop.columns(self.width()).get(key, (0, 0))
            if wide and left - 6 <= x <= left + wide + 6:
                return key
        return ""

    def mouseMoveEvent(self, event):
        self.hot = self.hit(event.position().x())
        self.setCursor(Qt.PointingHandCursor if self.hot else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mousePressEvent(self, event):
        key = self.hit(event.position().x()) if event.button() == Qt.LeftButton else ""
        if key:
            self.pop.sort(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(12, False))
        places, (by, down) = self.pop.columns(self.width()), self.pop.sorting
        for key, words in self.NAMES:
            if key not in places:
                continue
            left, wide = places[key]
            on = key in (by, self.hot)
            p.setPen(QColor(T["fg" if on else "mu"]))
            long = p.fontMetrics().horizontalAdvance(words)
            x = left + wide - long if key == "speed" else left
            p.drawText(QRectF(x, 0, long + 4, self.height()), Qt.AlignVCenter, words)
            if key == by:
                at = QPointF(x - 11 if key == "speed" else x + long + 10, self.height() / 2)
                k = 1 if down else -1
                p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([at + QPointF(-3.5, -1.7 * k), at + QPointF(0, 1.9 * k), at + QPointF(3.5, -1.7 * k)])
        p.fillRect(QRectF(0, self.height() - 1.3, self.width(), 1.3), wash(.10, "fg"))
        p.end()


class Foot(QWidget):
    """Низ окна: чем хороша выбранная модель, что учесть и одна кнопка."""

    def __init__(self, pop, parent):
        super().__init__(parent)
        self.pop, self.row, self.state = pop, None, {}
        self.go = Go(self)
        self.go.clicked.connect(lambda: pop.page.act(self.row["key"]))
        self.fresh = lens.Round("retry", "Обновить: вышла новая сборка",
                                lambda: pop.page.update_model(self.row["key"]), 38)
        self.trash = lens.Round("trash", "Удалить с компьютера",
                                lambda: pop.page.remove_model(self.row["key"]), 38)
        for button in (self.fresh, self.trash):
            button.setParent(self)
            button.hide()

    def put(self, row, state):
        key, s = row["key"], state
        self.row, self.state = row, state
        weight, gone = row["weight"], s["mark"] == "gone" and not s["have"]
        if s["busy"]:
            speed = next((part for part in (s["caption"] or "").split(" · ") if "/с" in part), "")
            self.go.set(f"{int(s['share'] * 100)}%" + (f" · {speed}" if speed else ""), s["share"])
        elif s.get("queued"):
            self.go.set("Убрать из очереди")
        elif s["have"]:
            self.go.set("Выбрана" if s["chosen"] else "Выбрать", quiet=bool(s["chosen"]))
        else:
            word = "Продолжить" if s["partial"] else "Всё равно скачать" if self.pop.room(key) == "no" \
                else "Скачать"
            self.go.set("Больше не скачать" if gone else f"{word} · {weight}", enabled=not gone)
        self.trash.setVisible(bool((s["have"] or s["partial"]) and not s["busy"]))
        self.fresh.setVisible(bool(s["mark"] == "update" and s["have"] and not s["busy"]))
        self.place()
        self.update()

    def place(self):
        base = min(230, max(190, self.width() // 3)) if not self.pop.narrow else 178
        wide = max(base, self.go.need())                # по словам: значку и подписи нужен воздух по краям
        x = self.width() - wide
        self.go.setGeometry(x, (self.height() - 46) // 2, wide, 46)
        for button in (self.trash, self.fresh):
            if button.isVisibleTo(self):
                x -= 46
                button.move(x, (self.height() - 38) // 2)
        self.edge = x - 16

    def resizeEvent(self, _):
        self.place()

    def facts(self):
        """Что хорошо и что учесть."""
        _, _, good, bad = self.pop.words(self.row)
        room, key = self.pop.room(self.row["key"]), self.row["key"]
        model = catalog.find(key)
        if room == "no" and model:
            bad = f"Нужно от {catalog.memory_for(model['gb'])} ГБ памяти, здесь {self.pop.memory()}"
        elif room == "tight":
            bad = "Впритык по памяти: закрой лишнее"
        elif key in self.pop.simple:             # в обычном выборе имя модели — справка, а не заголовок
            bad = self.row["name"]
        return [(name, text) for name, text in (("ok", good), ("note", bad)) if text]

    def paintEvent(self, _):
        if self.row is None:
            return
        from ..hotkey import art
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(13, False))
        facts = self.facts()
        y = self.height() / 2 - 11.5 * len(facts)
        for kind, words in facts:
            spot = QRectF(2, y + 3, 17, 17)
            if kind == "ok":
                art.sign(p, "ok", spot, T["ac"], 2.3)
            else:
                p.setPen(QPen(QColor(T["mu"]), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(spot.adjusted(1.5, 1.5, -1.5, -1.5))
                x = spot.center().x()
                p.drawLine(QPointF(x, spot.y() + 5), QPointF(x, spot.y() + 9))
                p.drawPoint(QPointF(x, spot.y() + 12))
            p.setPen(QColor(T["fg" if kind == "ok" else "mu"]))
            p.drawText(QRectF(28, y, self.edge - 28, 23), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(words, Qt.ElideRight, int(self.edge - 28)))
            y += 23
        p.end()


class Melt(QWidget):
    """Край списка растворяется в фоне окна: видно, что дальше есть ещё. У самого конца пропадает."""
    HIGH = 64

    def __init__(self, scroll):
        super().__init__(scroll.parentWidget())
        self.scroll = scroll
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")
        bar = scroll.verticalScrollBar()
        bar.valueChanged.connect(self.update)
        bar.rangeChanged.connect(self.update)

    def paintEvent(self, _):
        bar = self.scroll.verticalScrollBar()
        p = QPainter(self)
        paper = QColor(0, 0, 0) if lens.dark() else QColor(T["card"])
        high = min(self.HIGH, self.height() / 3)
        for left, near, far in ((bar.maximum() - bar.value(), self.height(), self.height() - high),
                                (bar.value(), 0, high)):
            share = min(1.0, left / 40)
            if share <= 0:
                continue
            fade = QLinearGradient(0, near, 0, far)
            for k in range(6):                     # плавная кривая, а не прямая: без видимой границы
                x = k / 5
                tone = QColor(paper)
                tone.setAlphaF(share * (1 - x * x * (3 - 2 * x)))
                fade.setColorAt(x, tone)
            p.fillRect(QRectF(0, min(near, far), self.width(), high), fade)
        p.end()


class Rise(QWidget):
    """Готовый снимок окна: вырастает из нижней панели и туда же уходит. Само окно в это время не пересчитывается."""
    IN, OUT = 360, 240

    def __init__(self, pop, shot, box, up, done=None):
        super().__init__(pop.parentWidget())
        self.shot, self.box, self.up, self.t, self.done, self.anim = shot, QRectF(box), up, 0.0, done, None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(pop.geometry())
        self.show()
        self.raise_()

    def go(self):
        self.anim = animate(self, 0.0, 1.0, self.IN if self.up else self.OUT, self.step, QEasingCurve.OutQuint if self.up else QEasingCurve.InOutCubic, self.over)

    def step(self, value):
        self.t = value
        self.update()

    def over(self):
        halt(self.anim)
        done, self.done = self.done, None
        if done:
            done()
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        v = self.t if self.up else 1 - self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(min(1.0, v * 1.5) if self.up else v)
        foot = QPointF(self.box.center().x(), self.box.bottom())
        k = .955 + .045 * v
        p.translate(foot + QPointF(0, 20 * (1 - v)))
        p.scale(k, k)
        p.translate(-foot)
        p.drawPixmap(QPointF(0, 0), self.shot)
        p.end()


class ModelPop(QWidget):
    """Прозрачный слой во всю страницу; само окно стоит над полем ввода."""
    kind = "text"

    def __init__(self, page):
        super().__init__(page)
        self.page, self.rows, self.narrow = page, [], False
        self.chosen, self.best = "", ""
        self.full = bool(page.box.host.settings.get(FULL))
        self.simple = {}               # обычный выбор: {ключ: (место, значок, для чего, почему)}
        self.high, self.was, self.k, self.anim = 0, 0, 1.0, None
        self.rise = None               # снимок, пока окно появляется
        self.body = QFrame(self)
        self.body.setObjectName("pop")
        try:
            value = float(page.box.host.settings.get(BALANCE, .5))
        except (TypeError, ValueError):
            value = .5
        self.balance = Balance(self.body, max(0.0, min(1.0, value)))
        self.balance.moved.connect(self.rebalance)
        self.modes = voiceparts.Marked((("plain", "Обычный", "ok"), ("full", "Расширенный", "grid")), "full" if self.full else "plain", 136)
        self.modes.setParent(self.body)
        self.modes.changed.connect(self.turn)
        self.keep = QTimer(self)       # настройку пишем, когда ползунок остановился
        self.keep.setSingleShot(True)
        self.keep.setInterval(500)
        self.keep.timeout.connect(lambda: page.remember_setting(BALANCE, round(self.balance.value, 2)))
        self.sorting = ("", True)      # столбец и «большие сверху»; пусто — порядок ползунка
        self.titles = Titles(self, self.body)
        self.foot = Foot(self, self.body)
        self.scroll = QScrollArea(self.body)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.holder = QWidget()
        self.scroll.setWidget(self.holder)
        self.melt = Melt(self.scroll)
        self.tick = QTimer(self)   # шторка чата ещё выезжает: следуем за плашкой
        self.tick.setInterval(50)
        self.tick.timeout.connect(self.place)
        self.hide()

    # --- сведения ---------------------------------------------------------------------
    def notes(self):
        return self.page.box.host.settings.get(fitness.KEY)

    def speed(self, key):
        return fitness.speed(key, self.notes())

    def memory(self):
        return max(1, round(self.page.ram or 0))

    def room(self, key):
        from . import store
        model = catalog.find(key)
        return store.fit(model["gb"], self.page.ram) if model else "ok"

    def mine(self):
        key = self.page.model
        return key if key and self.page.models.path(key) else ""

    def words(self, row):
        """(значок, строкой, чем хороша, что учесть)."""
        found = fitness.WORDS.get(row["key"])
        if found:
            return ("ai_" + found[0] if found[0] in LINES else found[0], *found[1:])
        return "letters", row["tag"], row["about"], ""

    # --- порядок ----------------------------------------------------------------------
    def ordered(self):
        notes = self.notes()

        def rank(row):
            key = row.row["key"]
            return (-fitness.score(key, self.balance.value, self.room(key), notes),
                    not row.state.get("have"))
        if self.simple:
            return sorted(self.rows, key=lambda row: self.simple[row.row["key"]][0])
        by, down = self.sorting
        if by:
            def value(row):
                key = row.row["key"]
                if by == "size":
                    return fitness.weight(key)
                if by == "speed":
                    return self.speed(key)[0]
                return dict(fitness.bars(key, notes)).get("Команды" if by == "orders" else "Язык", 0)
            return sorted(sorted(self.rows, key=rank), key=value, reverse=down)
        return sorted(self.rows, key=rank)

    def advised(self):
        """Кого советовать: решает ползунок, даже если таблицу отсортировали иначе."""
        if self.simple:
            return self.page.starter()
        notes = self.notes()
        known = [r.row["key"] for r in self.rows if r.row["key"] in fitness.FACTS]
        return max(known, key=lambda key: fitness.score(key, self.balance.value, self.room(key), notes), default="")

    def sort(self, key):
        by, down = self.sorting
        self.sorting = (key, True) if by != key else (key, False) if down else ("", True)
        self.titles.update()
        self.arrange()

    def columns(self, wide):
        """Столбцы строки: {имя: (слева, ширина)}. В узком окне шкалы уходят."""
        side = 14
        speed = 78
        made = {"speed": (wide - side - speed, speed)}
        x = wide - side - speed
        if wide >= 560:
            x -= 116
            made["tongue"] = (x, 82)
            x -= 112
            made["orders"] = (x, 82)
        x -= 88
        made["size"] = (x, 74)
        made["name"] = (side, x - side - 12)
        return made

    def rebalance(self, _=None):
        self.sorting = ("", True)
        self.titles.update()
        self.keep.start()
        self.arrange()
        self.pick(self.best)

    def arrange(self):
        line = self.ordered()
        self.best = self.advised()
        for number, row in enumerate(line):
            row.setFixedSize(self.holder.width(), self.step)
            row.put(row.state, row.row["key"] == self.best)
            row.move_to(number * self.step)

    def pick(self, key, by_hand=False):
        row = next((r for r in self.rows if r.row["key"] == key), None) or next(iter(self.rows), None)
        if row is None:
            return
        self.chosen = row.row["key"]
        self.foot.put(row.row, row.state)
        for item in self.rows:
            item.update()
        if not by_hand:
            self.scroll.verticalScrollBar().setValue(0)

    # --- жизнь окна -------------------------------------------------------------------
    def open_for(self, kind="text"):
        self.show()
        self.raise_()
        self.tick.start()
        self.chosen = ""
        self.build()
        QTimer.singleShot(0, self.place)
        QTimer.singleShot(80, self.place)
        if not reduced_motion() and self.page.isVisible():
            self.place()
            shot = self.photo()
            self.settle()
            self.rise = Rise(self, shot, self.body.geometry(), True, self.settle)
            self.body.hide()
            self.update()
            self.rise.go()

    def settle(self):
        """Снимок доехал (или человек уже нажал): дальше живое окно."""
        rise, self.rise = self.rise, None
        self.body.show()
        if rise is not None and rise.done is not None:
            rise.done = None
            rise.over()
        self.update()

    def photo(self):
        ratio = self.devicePixelRatioF()
        shot = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
        shot.setDevicePixelRatio(ratio)
        shot.fill(Qt.transparent)
        self.render(shot, QPoint(0, 0), QRegion(self.rect()), QWidget.DrawChildren)
        return shot

    def hide(self):
        """Уходит туда же, откуда вырос; само окно свободно сразу."""
        if self.isVisible() and self.rise is None and not reduced_motion() and self.window().isVisible() and not self.window().isMinimized():
            leaving = Rise(self, self.photo(), self.body.geometry(), False)
            super().hide()
            return leaving.go()
        super().hide()

    def turn(self, mode):
        """Обычный выбор ↔ расширенный: окно плавно меняет рост."""
        self.settle()
        self.full = mode == "full"
        self.page.remember_setting(FULL, self.full)
        self.was, self.k = self.body.height(), 0.0
        self.build()
        halt(self.anim)

        def go(value):
            self.k = value
            self.place()
        self.anim = animate(self, 0.0, 1.0, 260, go, QEasingCurve.OutCubic)

    def build(self):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        items = [item for item in self.page.rows("text") if not item.get("group")]
        self.simple = {} if self.full else fitness.plain([i["key"] for i in items], self.page.starter(), self.room, self.mine(), self.notes())
        if self.simple:
            items = [item for item in items if item["key"] in self.simple]
        self.rows = [Row(self, self.holder, "text", item) for item in items]
        for row in self.rows:
            row.move(0, -999)
            row.state = self.page.state(row.row["key"])
            row.show()
        self.balance.update()
        self.place()
        self.arrange()
        known = {row.row["key"] for row in self.rows}
        busy = next((r.row["key"] for r in self.rows if r.state["busy"]), "")
        self.pick(self.chosen if self.chosen in known else busy or self.best or self.mine(), True)

    def dock_width(self):
        """Ширина по содержимому: пустоты посередине нет. Шире нижней панели LOVI AI не бывает."""
        dock = getattr(self.page, "dock", None)
        room = dock.width() if dock is not None and dock.width() > 100 else MOST
        return max(COLUMN + 24, min(room, self.need() if self.simple else MOST, self.width() - 16))

    def need(self):
        """Сколько места просят слова обычного выбора."""
        long = lambda size, bold, words: QFontMetricsF(font(size, bold)).horizontalAdvance(words)
        rows = [63 + max(long(15, True, self.simple[k][2]) + 90, long(13, False, self.simple[k][3])) + 34 + 62 for k in self.simple]
        head = QFontMetricsF(heading(19)).horizontalAdvance("Какую модель поставить?") + self.modes.width() + 48
        facts = [28 + long(13, False, words) + 40 + 210 for row in self.rows for words in (self.words(row.row)[2], row.row["name"])]
        return round(max([head, *rows, *facts]) + 2 * SIDE)

    def sync(self):
        if not self.isVisible():
            return
        for row in self.rows:
            row.put(self.page.state(row.row["key"]), row.row["key"] == self.best)
            if row.row["key"] == self.chosen:
                self.foot.put(row.row, row.state)
        self.place()

    step = STEP

    def place(self):
        dock = self.page.dock
        top = dock.mapTo(self.page, QPoint(0, 0)) - self.pos()
        wide = self.dock_width()
        inner = wide - 2 * SIDE
        self.narrow = wide < (min(self.need(), WIDE) if self.simple else WIDE)
        count = max(1, len(self.rows))
        plain = bool(self.simple)
        fixed = 20 + HEAD + (BAR + GAP if self.narrow else 0) + (0 if plain else BAR + GAP + TITLES) + 4 + FOOT + 12
        spare = max(2 * TIGHT, top.y() - 18 - fixed)
        step = PLAIN if plain else max(TIGHT, min(STEP, spare // count))
        tall = min(spare, step * count)
        moved = step != self.step
        self.step = step
        high = fixed + tall
        now = round(self.was + (high - self.was) * self.k) if self.k < 1 else high
        middle = top.x() + dock.width() // 2                 # над серединой нижней панели
        self.body.setGeometry(max(8, min(middle - wide // 2, self.width() - wide - 8)), max(8, top.y() - now - 10),
                              wide, now)
        y = 20 + HEAD
        if self.narrow:                        # узкое окно: переключатель под заголовком
            self.modes.move(SIDE + 8, y)
            y += BAR + GAP
        else:
            self.modes.move(wide - SIDE - self.modes.width() - 4, 22)
        self.balance.setVisible(not plain)
        self.titles.setVisible(not plain)
        if not plain:
            self.balance.setGeometry(SIDE, y, inner, BAR)
            y += BAR + GAP
        if not plain:
            self.titles.setGeometry(SIDE, y, inner, TITLES)
            y += TITLES
        y += 4
        self.scroll.setGeometry(SIDE, y, inner, tall)
        self.melt.setGeometry(self.scroll.geometry())
        self.melt.raise_()
        self.foot.setGeometry(SIDE + 12, y + tall + 4, inner - 12, FOOT)
        size = (inner, step * count)
        if moved or (self.holder.width(), self.holder.height()) != size:
            self.holder.setFixedSize(*size)
            self.arrange()
        self.update()

    def resizeEvent(self, _):
        if self.rows:
            self.place()

    def paintEvent(self, _):
        if self.rise is not None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.body.geometry()).adjusted(.5, .5, -.5, -.5)
        for grow, alpha in ((14, 6), (9, 8), (5, 10)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(29, 20, 10, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 26 + grow, 26 + grow)
        p.setPen(QPen(lens.tint("fg", .12), 1))
        p.setBrush(QColor(0, 0, 0) if lens.dark() else QColor(T["card"]))   # как нижняя панель
        p.drawRoundedRect(box, 26, 26)
        x, y = box.x() + SIDE + 13, box.y() + 18
        room = box.width() - 2 * SIDE - 13 - (0 if self.narrow else self.modes.width() + 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(19))
        p.drawText(QRectF(x, y, room, 26), Qt.AlignVCenter, "Какую модель поставить?")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(13, False))
        p.drawText(QRectF(x, y + 26, room, 20), Qt.AlignVCenter, p.fontMetrics().elidedText(self.about(), Qt.ElideRight, int(room)))
        p.end()

    def about(self):
        if self.simple:
            return "Подобрал под этот компьютер"
        words = f"На этом компьютере {self.memory()} ГБ памяти" if self.page.ram else "Всё работает на этом компьютере"
        seen = (self.notes() or {}).get("seen")
        return words + ("" if seen else ", скорость примерная")

    def mousePressEvent(self, event):
        if self.rise is not None:
            return self.settle()
        if not self.body.geometry().contains(event.position().toPoint()):
            self.hide()

    def hideEvent(self, _):
        if self.rise is not None:
            self.settle()
        self.tick.stop()
