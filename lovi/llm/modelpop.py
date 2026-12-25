"""Окно моделей LOVI AI, «Подбор»: ползунок «Быстрее — Умнее» расставляет модели по местам,
слева — выбранная: сила, скорость на этом компьютере и одна кнопка.

Интерфейс как у прежней шторки (open_for, build, sync, hide, kind), чтобы страница не менялась."""
import math

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QScrollArea, QWidget

from .. import voiceparts
from ..mosaic import soft_copy
from ..parts import font
from ..showcase import glass_lens, sign
from ..toolparts import heading
from ..voiceparts import badge, cool, pick
from ..widgets import T
from . import catalog, fitness, lens

COLUMN = 392           # уже этого окно не бывает
WIDE = 620             # уже — карточка встаёт под список
HERO, GAP = 304, 10
STEP, TIGHT = 67, 54   # шаг строк: обычный и для невысокого окна
HEAD, BAR, FOOT = 58, 42, 26
BALANCE = "llm_balance"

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


_art = {}


def art(glyph, gb, ratio):
    """Крупная иллюстрация 210×146: пластина, шар (чем тяжелее модель, тем больше) и стекло."""
    key = (glyph, gb, ratio, T["bg"], T["soft"], T["card"], T["ac"], T["fg"])
    if key in _art:
        return _art[key]
    k = 2 * ratio

    def canvas():
        image = QImage(round(210 * k), round(146 * k), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(k, k)
        p.setPen(Qt.NoPen)
        return image, p

    whole = QRectF(0, 0, 210, 146)
    behind, p = canvas()
    p.save()
    p.translate(80, 68)
    p.rotate(-9)
    p.setBrush(QColor(T["soft"]).lighter(112) if night() else QColor(T["soft"]).darker(103))
    p.drawRoundedRect(QRectF(-64, -54, 128, 108), 25, 25)
    p.restore()
    size = 21 + math.sqrt(max(gb, .5)) * 5.6      # радиус шара
    p.setBrush(QColor(T["ac"]))
    p.drawEllipse(QPointF(158, 46 + (size - 24) * .35), size, size)
    p.end()
    pane = QRectF(33, 38, 146, 100)
    shape = QPainterPath()
    shape.addRoundedRect(pane, 27, 27)
    image, p = canvas()
    p.setPen(Qt.NoPen)
    p.drawImage(whole, behind)
    for grow, alpha in ((6, 5), (4, 7), (2, 9)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(pane.adjusted(-grow, -grow + 4, grow, grow + 4), 27 + grow, 27 + grow)
    base = QImage(behind.size(), QImage.Format_RGB32)
    base.fill(cool())
    q = QPainter(base)
    q.drawImage(0, 0, behind)
    q.end()
    p.save()
    p.setClipPath(shape)
    p.drawImage(whole, soft_copy(base, 9 * ratio))
    veil = QColor(T["soft" if night() else "card"])
    veil.setAlpha(125)
    p.fillRect(pane, veil)
    p.restore()
    rim = QLinearGradient(0, pane.top(), 0, pane.bottom())
    rim.setColorAt(0, QColor(255, 255, 255, 60 if night() else 245))
    rim.setColorAt(1, QColor(255, 255, 255, 16 if night() else 100))
    p.setPen(QPen(rim, 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(shape)
    mark(p, glyph, QRectF(pane.center().x() - 22, pane.center().y() - 22, 44, 44), T["fg"], 1.7)
    p.end()
    if len(_art) > 24:
        _art.clear()
    _art[key] = image
    return image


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

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.pop.chosen == self.row["key"]
        shape = QPainterPath()
        shape.addRoundedRect(box, 18, 18)
        p.fillPath(shape, cool())
        if self.state.get("busy"):   # ход скачивания заливает саму строку
            p.save()
            p.setClipPath(shape)
            p.fillRect(QRectF(box.x(), box.y(), box.width() * self.state["share"], box.height()), wash(.2))
            p.restore()
        elif self.underMouse() and not on:
            p.fillPath(shape, wash(.04, "fg"))
        if on or self.hasFocus():
            p.setPen(pick())
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
        dim = not self.state.get("have") and (self.pop.room(self.row["key"]) == "no"
                                              or self.state.get("mark") == "gone")
        p.setOpacity(.6 if dim else 1)
        middle = self.height() / 2
        p.drawImage(QRectF(10, middle - 23, 46, 46), badge(self.pop.words(self.row)[0]))
        first, second = self.right()
        p.setFont(font(14, True))
        bold = p.fontMetrics().horizontalAdvance(first)
        p.setPen(QColor(T["fg"]))
        edge = self.width() - 15
        p.drawText(QRectF(edge - bold - 2, middle - 20, bold + 2, 20), Qt.AlignRight | Qt.AlignVCenter, first)
        p.setFont(font(12, False))
        thin = p.fontMetrics().horizontalAdvance(second)
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(edge - thin - 2, middle, thin + 2, 18), Qt.AlignRight | Qt.AlignVCenter, second)
        room = edge - max(bold, thin) - 14 - 64
        label = "твоя" if self.state.get("have") and self.state.get("chosen") else "советую" if self.top else ""
        p.setFont(font(11, True))
        extra = p.fontMetrics().horizontalAdvance(label) + 24 if label else 0
        p.setFont(font(14, True))
        name = p.fontMetrics().elidedText(self.row["name"], Qt.ElideRight, int(room - extra))
        wide = p.fontMetrics().horizontalAdvance(name)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(64, middle - 20, wide + 2, 20), Qt.AlignVCenter, name)
        if label:
            tag(p, 64 + wide + 8, middle - 10, label)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(64, middle, room, 18), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.note(), Qt.ElideRight, int(room)))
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
        p.drawText(box, Qt.AlignCenter, text)
        p.end()


class Hero(QWidget):
    """Карточка выбранной модели."""

    def __init__(self, pop, parent):
        super().__init__(parent)
        self.pop, self.row, self.state = pop, None, {}
        self.goal, self.old, self.mix = {}, {}, 1.0
        self.picture, self.before = None, None
        self.run = QVariantAnimation(self)
        self.run.setDuration(480)
        self.run.setEasingCurve(QEasingCurve.OutQuint)
        self.run.setStartValue(0.0)
        self.run.setEndValue(1.0)
        self.run.valueChanged.connect(self.turn)
        self.go = Go(self)
        self.go.clicked.connect(lambda: pop.page.act(self.row["key"]))
        self.fresh = lens.Round("retry", "Обновить: вышла новая сборка",
                                lambda: pop.page.update_model(self.row["key"]), 34)
        self.trash = lens.Round("trash", "Удалить с компьютера",
                                lambda: pop.page.remove_model(self.row["key"]), 34)
        for button in (self.fresh, self.trash):
            button.setParent(self)
            button.hide()

    def turn(self, value):
        self.mix = float(value)
        self.update()

    def now(self, name):
        goal = self.goal.get(name, 0.0)
        return self.old.get(name, 0.0) + (goal - self.old.get(name, 0.0)) * self.mix

    def put(self, row, state):
        key, s = row["key"], state
        bars = dict(fitness.bars(key, self.pop.notes()))
        picture = (self.pop.words(row)[0], (catalog.find(key) or {"gb": 4})["gb"])
        if self.row is None or key != self.row["key"] or bars != self.goal:
            self.old = {name: self.now(name) for name in {*self.goal, *bars}}
            self.before = self.picture if self.picture != picture else None
            self.goal, self.picture = bars, picture
            self.run.stop()
            if calm(self):
                self.turn(1.0)
            else:
                self.mix = 0.0
                self.run.start()
        self.row, self.state = row, state
        weight, gone = row["weight"], s["mark"] == "gone" and not s["have"]
        if s["busy"]:
            self.go.set(f"{s['caption'] or 'Качаю'} · {int(s['share'] * 100)}%", s["share"])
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
        self.go.setGeometry(14, self.height() - 14 - 42, self.width() - 28, 42)
        self.trash.move(self.width() - 44, 10)
        self.fresh.move(self.width() - 44, 46)

    def resizeEvent(self, _):
        self.place()

    def facts(self):
        """Что хорошо и что учесть; в узком окне на это нет места."""
        if self.pop.narrow:
            return []
        _, _, good, bad = self.pop.words(self.row)
        room, key = self.pop.room(self.row["key"]), self.row["key"]
        model = catalog.find(key)
        if room == "no" and model:
            bad = f"Нужно от {catalog.memory_for(model['gb'])} ГБ памяти, здесь {self.pop.memory()}"
        elif room == "tight":
            bad = "Впритык по памяти: закрой лишнее"
        return [(name, text) for name, text in (("check", good), ("note", bad)) if text]

    def paintEvent(self, _):
        if self.row is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        facts, wide = self.facts(), self.width() - 28
        text = 30 + 26 * len(self.goal) + 6 + 23 * len(facts)
        spare = self.height() - 28 - 42 - 12 - text
        y = 14.0
        if spare >= 74:   # картинка занимает, что осталось; тесно — обходимся без неё
            high = min(146.0, spare)
            spot = QRectF(self.width() / 2 - 105 * high / 146, 12, 210 * high / 146, high)
            ratio = self.devicePixelRatioF()
            if self.before and self.mix < 1:
                p.setOpacity(1 - self.mix)
                p.drawImage(spot, art(*self.before, ratio))
                p.setOpacity(self.mix)
            p.drawImage(spot, art(*self.picture, ratio))
            p.setOpacity(1)
            y = 12 + high + 8 + max(0.0, min(14.0, (spare - 154) / 2))
        p.setFont(heading(16))
        label = "советую" if self.pop.best == self.row["key"] else ""
        limit = wide - (80 if label else 0) - (40 if spare < 74 and self.trash.isVisibleTo(self) else 0)
        name = p.fontMetrics().elidedText(self.row["name"], Qt.ElideRight, int(limit))
        long = p.fontMetrics().horizontalAdvance(name)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(14, y, long + 4, 24), Qt.AlignVCenter, name)
        if label:
            tag(p, 14 + long + 9, y + 12.5, label)
        y += 32
        if self.height() < 180:   # совсем тесно: остаются имя и кнопка
            return p.end()
        mine = self.pop.mine()
        ticks = dict(fitness.bars(mine, self.pop.notes())) if mine and mine != self.row["key"] else {}
        for title in self.goal:
            p.setFont(font(12, False))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(14, y, 70, 20), Qt.AlignVCenter, title)
            rail = QRectF(86, y + 6.5, wide - 72, 7)
            p.setPen(Qt.NoPen)
            p.setBrush(wash(.1, "fg"))
            p.drawRoundedRect(rail, 3.5, 3.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(rail.x(), rail.y(), max(7.0, rail.width() * self.now(title) / 100), 7),
                              3.5, 3.5)
            if title in ticks:   # где на этой шкале моя нынешняя модель
                p.setBrush(QColor(T["fg"]))
                p.drawRoundedRect(QRectF(rail.x() + (rail.width() - 3) * ticks[title] / 100, y + 3.5, 3, 13),
                                  1.5, 1.5)
            y += 26
        y += 6
        p.setFont(font(12, False))
        for kind, words in facts:
            spot = QRectF(14, y + 1.5, 17, 17)
            if kind == "check":
                p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([spot.topLeft() + QPointF(3, 9), spot.topLeft() + QPointF(7, 13),
                                spot.topLeft() + QPointF(14.5, 4.5)])
            else:
                p.setPen(QPen(QColor(T["mu"]), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(spot.adjusted(1.5, 1.5, -1.5, -1.5))
                x = spot.center().x()
                p.drawLine(QPointF(x, spot.y() + 5), QPointF(x, spot.y() + 9))
                p.drawPoint(QPointF(x, spot.y() + 12))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(40, y, wide - 26, 20), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(words, Qt.ElideRight, int(wide - 26)))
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


class ModelPop(QWidget):
    """Прозрачный слой во всю страницу; само окно стоит над полем ввода."""
    kind = "text"

    def __init__(self, page):
        super().__init__(page)
        self.page, self.rows, self.narrow = page, [], False
        self.chosen, self.best = "", ""
        self.body = QFrame(self)
        self.body.setObjectName("pop")
        try:
            value = float(page.box.host.settings.get(BALANCE, .5))
        except (TypeError, ValueError):
            value = .5
        self.balance = Balance(self.body, max(0.0, min(1.0, value)))
        self.balance.moved.connect(self.rebalance)
        self.keep = QTimer(self)       # настройку пишем, когда ползунок остановился
        self.keep.setSingleShot(True)
        self.keep.setInterval(500)
        self.keep.timeout.connect(lambda: page.remember_setting(BALANCE, round(self.balance.value, 2)))
        self.hero = Hero(self, self.body)
        self.scroll = QScrollArea(self.body)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.holder = QWidget()
        self.scroll.setWidget(self.holder)
        self.melt = Melt(self.scroll)
        self.hint = QLabel(self.body)
        self.hint.setObjectName("muted")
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
        return sorted(self.rows, key=rank)

    def rebalance(self, _=None):
        self.keep.start()
        self.arrange()
        self.pick(self.best)

    def arrange(self):
        line = self.ordered()
        self.best = line[0].row["key"] if line and line[0].row["key"] in fitness.FACTS else ""
        for number, row in enumerate(line):
            row.setFixedSize(self.holder.width(), self.step - 7)
            row.put(row.state, row.row["key"] == self.best)
            row.move_to(number * self.step)

    def pick(self, key, by_hand=False):
        row = next((r for r in self.rows if r.row["key"] == key), None) or next(iter(self.rows), None)
        if row is None:
            return
        self.chosen = row.row["key"]
        self.hero.put(row.row, row.state)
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

    def build(self):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = [Row(self, self.holder, "text", item) for item in self.page.rows("text")
                     if not item.get("group")]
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
        """Окно моделей шириной с нижнюю панель LOVI AI."""
        dock = getattr(self.page, "dock", None)
        wide = dock.width() if dock is not None and dock.width() > 100 else 760
        return max(COLUMN + 24, min(wide, self.width() - 16))

    def sync(self):
        if not self.isVisible():
            return
        for row in self.rows:
            row.put(self.page.state(row.row["key"]), row.row["key"] == self.best)
            if row.row["key"] == self.chosen:
                self.hero.put(row.row, row.state)
        self.place()

    step = STEP

    def place(self):
        dock = self.page.dock
        top = dock.mapTo(self.page, QPoint(0, 0)) - self.pos()
        wide = self.dock_width()
        inner = wide - 28
        self.narrow = wide < WIDE
        count = max(1, len(self.rows))
        foot = 0 if self.narrow else FOOT
        fixed = 14 + HEAD + BAR + GAP + foot + 14
        spare = max(180, top.y() - 18 - fixed)
        if self.narrow:   # карточка под списком, без картинки
            low = 214 if spare > 214 + GAP + 2 * TIGHT else 100
            tall = max(TIGHT * 2, min(TIGHT * count - 7, spare - low - GAP))
            step, inside = TIGHT, tall + GAP + low
        else:
            step = max(TIGHT, min(STEP, (spare + 7) // count))
            tall = inside = min(spare, max(step * count - 7, 300))
        moved = step != self.step
        self.step = step
        high = fixed + inside
        self.body.setGeometry(max(8, min(top.x(), self.width() - wide - 8)), max(8, top.y() - high - 10),
                              wide, high)
        y = 14 + HEAD
        side = 0 if self.narrow else HERO + GAP       # ползунок над списком, карточка слева во всю высоту
        self.balance.setGeometry(14 + side, y, inner - side, BAR)
        y += BAR + GAP
        if self.narrow:
            self.scroll.setGeometry(14, y, inner, tall)
            self.hero.setGeometry(14, y + tall + GAP, inner, low)
        else:
            self.hero.setGeometry(14, y - BAR - GAP, HERO, tall + BAR + GAP)
            self.scroll.setGeometry(14 + HERO + GAP, y, inner - HERO - GAP, tall)
        self.melt.setGeometry(self.scroll.geometry())
        self.melt.raise_()
        size = (self.scroll.width(), step * count - 7)
        if moved or (self.holder.width(), self.holder.height()) != size:
            self.holder.setFixedSize(*size)
            self.arrange()
        self.hint.setStyleSheet(f"color:{T['mu']}; font-size:12px;")
        self.hint.setGeometry(20, high - FOOT - 8, wide - 40, 20)
        text = "Скачивается один раз и дальше работает без интернета"
        if self.mine() and not self.narrow:
            text += ". Чёрточка на шкалах: твоя нынешняя модель"
        self.hint.setText(text)
        self.hint.setVisible(not self.narrow)
        self.update()

    def resizeEvent(self, _):
        if self.rows:
            self.place()

    def paintEvent(self, _):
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
        x, y = box.x() + 16, box.y() + 12
        p.drawImage(QRectF(x, y, 48, 48), badge("ai_spark"))
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(17))
        p.drawText(QRectF(x + 58, y + 1, box.width() - 90, 24), Qt.AlignVCenter, "Какую модель поставить?")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(13, False))
        p.drawText(QRectF(x + 58, y + 24, box.width() - 90, 20), Qt.AlignVCenter, self.about())
        p.end()

    def about(self):
        words = f"На этом компьютере {self.memory()} ГБ памяти" if self.page.ram else "Всё работает на этом компьютере"
        seen = (self.notes() or {}).get("seen")
        return words + (", скорость измерена на нём" if seen else ", скорость пока примерная")

    def mousePressEvent(self, event):
        if not self.body.geometry().contains(event.position().toPoint()):
            self.hide()

    def hideEvent(self, _):
        self.tick.stop()
