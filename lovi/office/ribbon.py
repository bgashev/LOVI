"""Лента офисных инструментов: вкладки сверху, под ними группы команд на прохладной подложке.

Крупная команда — значок над подписью, мелкие идут столбиками, у части есть меню ▾.
Описание вкладки — список групп: (название, [пункты]). Пункт — кортеж:
  ("big", значок, подпись, действие, клавиши, меню?)
  ("small", значок, подпись, действие, клавиши, меню?)
  ("icon", значок, подсказка, действие, клавиши, цвет_полоски или None)
  ("word", подпись, действие)              — команда-слово (имя функции)
  ("drop", ключ, ширина, текст_по_вызову)  — выпадающий список
  ("col", [пункты]) / ("row", [пункты])    — столбик или ряд
  ("widget", готовый_виджет)

Группы, где только «big» и «small» (в том числе в столбиках), рисуются в одну строку: значок + подпись
в строке, высота 36. Если лента не помещается, такие группы сжимаются справа налево: сначала теряют подписи
(остаются значки с подсказками), потом сворачиваются в одну кнопку с меню. Группы со списками, рядами значков
и виджетами не сжимаются.
"""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel,
                               QMenu, QVBoxLayout, QWidget, QWidgetAction)

from ..parts import font
from ..showcase import glass_lens
from ..voiceparts import cool
from ..widgets import T, round_menu
from . import glyphs

BOX = 72        # высота подложки группы, если в ленте есть двухрядные группы
LINE_BOX = 44   # высота подложки, когда все группы в одну строку
LABEL = 14      # подпись группы под ней (только в высокой ленте)


def lens_tone():
    """Подсветка под мышью: светлее подложки, в тёмной теме — чуть ярче."""
    dark = QColor(T["bg"]).lightness() < 128
    return QColor(255, 255, 255, 30 if dark else 200)


def place_tabs(page, tabs, top, side, width):
    """Вкладки: в строке заголовка по центру, если там хватает места (под названием документа и до
    кнопок справа), иначе строкой ниже. Возвращает y, с которого начинается лента."""
    left = side + 52 + 200
    right = page.cap.x() - 16
    x = max((width - tabs.width()) // 2, left)
    page.tabs_inline = x + tabs.width() <= right
    if page.tabs_inline:
        tabs.move(x, top + (40 - tabs.height()) // 2)
        return top + 56
    tabs.move((width - tabs.width()) // 2, top + 50)
    return top + 96


class RButton(QAbstractButton):
    """Кнопка ленты: крупная, мелкая с подписью, только значок или слово."""
    menu_wanted = Signal()

    def __init__(self, kind, glyph, text, tip="", keys="", caret=False, bar=None, parent=None):
        super().__init__(parent)
        self.kind, self.glyph, self.caret, self.bar = kind, glyph, caret, bar
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        name = tip or text
        self.setToolTip(f"{name}  ·  {keys}" if keys else name)
        self.setAccessibleName(name)
        self.on = False
        self.compact = False
        self.action = None
        f = font(11 if kind in ("big", "word") else 12, kind == "word")
        if kind != "word":
            f.setWeight(f.Weight.Medium)
        self.setFont(f)
        if kind == "big":
            self.setFixedSize(max(60, self.fontMetrics().horizontalAdvance(text) + (34 if caret else 22)), 64)
        elif kind == "small":
            wide = 16 + 6 + self.fontMetrics().horizontalAdvance(text) + 18 + (14 if caret else 0)
            self.setFixedSize(wide, 31)
        elif kind == "word":
            self.setFixedSize(self.fontMetrics().horizontalAdvance(text) + 16, 31)
        elif kind == "line":
            self.full_w = 10 + 18 + 7 + self.fontMetrics().horizontalAdvance(text) + 13 + (13 if caret else 0)
            self.setFixedSize(self.full_w, 36)
        else:
            self.setFixedSize(31, 31)

    def set_compact(self, on):
        """Только значок (подпись уходит в подсказку)."""
        if self.kind == "line" and on != self.compact:
            self.compact = on
            self.setFixedSize(36 if on else self.full_w, 36)
            self.update()

    def set_on(self, on):
        if on != self.on:
            self.on = on
            self.update()

    def sizeHint(self):
        return self.size()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if self.on:
            glass_lens(p, rect, 10)
            p.setBrush(Qt.NoBrush)
            accent = QColor(T["ac"])
            accent.setAlpha(140)
            p.setPen(QPen(accent, 1.6))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 9, 9)
        elif self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            p.setBrush(lens_tone())
            p.drawRoundedRect(rect, 10, 10)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.4))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 9, 9)
        ink = QColor(T["fg"])
        if not self.isEnabled():
            ink.setAlpha(100)
        p.setPen(ink)
        p.setFont(self.font())
        if self.kind == "big":
            glyphs.draw(p, self.glyph, QRectF(self.width() / 2 - 11, 9, 22, 22), ink)
            text = self.text()
            wide = self.fontMetrics().horizontalAdvance(text) + (9 if self.caret else 0)
            left = (self.width() - wide) / 2
            p.drawText(QRectF(left, 36, wide, 18), Qt.AlignLeft | Qt.AlignVCenter, text)
            if self.caret:
                self.paint_caret(p, left + wide - 5, 45, ink)
        elif self.kind == "small":
            glyphs.draw(p, self.glyph, QRectF(8, 7.5, 16, 16), ink)
            p.drawText(QRectF(30, 0, self.width() - 30, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       self.text())
            if self.caret:
                self.paint_caret(p, self.width() - 9, 16, ink)
        elif self.kind == "line":
            if self.compact:
                glyphs.draw(p, self.glyph, QRectF(9, 9, 18, 18), ink)
                if self.caret:
                    self.paint_caret(p, 29, 29, ink)
            else:
                glyphs.draw(p, self.glyph, QRectF(10, 9, 18, 18), ink)
                p.drawText(QRectF(35, 0, self.width() - 35, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                           self.text())
                if self.caret:
                    self.paint_caret(p, self.width() - 12, 18, ink)
        elif self.kind == "word":
            p.drawText(self.rect(), Qt.AlignCenter, self.text())
        else:
            glyphs.draw(p, self.glyph, QRectF(7.5, 7.5 - (2 if self.bar else 0), 16, 16), ink)
            if self.bar:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(self.bar() if callable(self.bar) else self.bar))
                p.drawRoundedRect(QRectF(8, 23, 15, 3), 1.5, 1.5)

    @staticmethod
    def paint_caret(p, x, y, ink):
        tone = QColor(ink)
        tone.setAlpha(150)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        p.drawPolygon(QPolygonF([QPointF(x - 3.5, y - 1.5), QPointF(x + 3.5, y - 1.5), QPointF(x, y + 2.5)]))
        p.restore()


class Drop(QAbstractButton):
    """Выпадающий список ленты: текущее значение на светлой пилюле и стрелка."""

    def __init__(self, wide, text_of, tip, parent=None):
        super().__init__(parent)
        self.text_of = text_of
        from PySide6.QtWidgets import QSizePolicy
        self.setMinimumWidth(wide)            # ряд списков тянется до ширины ряда значков под ним
        self.setFixedHeight(31)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        f = font(12, False)
        f.setWeight(f.Weight.Medium)
        self.setFont(f)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        tone = lens_tone()
        tone.setAlpha(min(255, tone.alpha() + (55 if self.underMouse() else 25)))
        p.setBrush(tone)
        p.drawRoundedRect(rect, 10, 10)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.4))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 9, 9)
        p.setPen(QColor(T["fg"]))
        p.setFont(self.font())
        text = p.fontMetrics().elidedText(str(self.text_of()), Qt.ElideRight, self.width() - 30)
        p.drawText(QRectF(10, 0, self.width() - 28, self.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
        glyphs.draw(p, "down", QRectF(self.width() - 20, 9, 13, 13), QColor(T["mu"]))


class Box(QWidget):
    """Подложка группы: скруглённая прохладная плашка."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        radius = min(18, self.height() / 2 - 2)
        p.drawRoundedRect(QRectF(self.rect()), radius, radius)


def flat(entries):
    """Пункты группы одним списком, если там только big и small (в столбиках тоже); иначе None."""
    out = []
    for entry in entries:
        if entry[0] in ("big", "small"):
            out.append(entry)
        elif entry[0] in ("col", "row") and all(sub[0] in ("big", "small") for sub in entry[1]):
            out.extend(entry[1])
        else:
            return None
    return out


class Group(QWidget):
    """Группа ленты. Однострочная (squeezable) умеет сжиматься: 0 — значки с подписями, 1 — только значки,
    2 — одна кнопка с меню."""

    def __init__(self, name, box_h, caption=True, squeezable=False, parent=None):
        super().__init__(parent)
        self.name, self.level, self.squeezable = name, 0, squeezable
        self.items = []     # однострочные кнопки
        self.head = None    # кнопка свёрнутой группы
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        self.box = Box()
        self.box.setFixedHeight(box_h)
        self.row = QHBoxLayout(self.box)
        self.row.setContentsMargins(4, 4, 4, 4)
        self.row.setSpacing(2)
        if squeezable:
            self.row.setAlignment(Qt.AlignVCenter)
        column.addWidget(self.box)
        if caption:
            label = QLabel(name)
            label.setAlignment(Qt.AlignCenter)
            label.setFixedHeight(LABEL - 2)
            label.setFont(font(10, False))
            label.setStyleSheet(f"color: {T['mu']}; background: transparent;")
            column.addWidget(label)

    def width_at(self, level):
        if not self.squeezable:
            return self.sizeHint().width()
        gaps = 2 * (len(self.items) - 1)
        if level == 0:
            return 8 + sum(b.full_w for b in self.items) + gaps
        if level == 1:
            return 8 + 36 * len(self.items) + gaps
        return 8 + self.head.full_w

    def set_level(self, level):
        if not self.squeezable:
            return
        self.level = level
        for item in self.items:
            item.set_compact(level == 1)
            item.setVisible(level < 2)
        self.head.setVisible(level == 2)

    def refresh(self):
        if self.head is not None:
            self.head.set_on(any(item.on for item in self.items))


class Ribbon(QWidget):
    """Лента одной вкладки. act(действие, кнопка) зовётся при нажатии; pick(ключ, кнопка) —
    при нажатии на выпадающий список."""

    def __init__(self, act, pick, parent=None):
        super().__init__(parent)
        self.act, self.pick = act, pick
        self.buttons = {}   # действие → кнопка (чтобы подсвечивать включённое)
        self.drops = {}
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(5)
        self.groups = []
        self.setFixedHeight(BOX + LABEL + 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def fit(self):
        """Сжать группы справа налево, пока лента не поместится: сначала без подписей, потом в меню."""
        if not self.groups:
            return
        room = self.width() - 2 * self.row.spacing()
        for group in self.groups:
            group.set_level(0)

        def need():
            return sum(g.width_at(g.level) for g in self.groups) + self.row.spacing() * (len(self.groups) - 1)

        for level in (1, 2):
            for group in reversed(self.groups):
                if need() <= room:
                    return
                if group.squeezable:
                    group.set_level(level)

    def make_head(self, group):
        glyph = group.items[0].glyph
        head = RButton("line", glyph, group.name, tip=group.name, caret=True)
        head.clicked.connect(lambda _=False, group=group, head=head: self.open_group(group, head))
        return head

    def open_group(self, group, head):
        box = round_menu(QMenu(head))
        box.setStyleSheet(menu_style())
        for item in group.items:
            action = box.addAction(item.text())
            action.setIcon(QIcon(glyphs.pixmap(item.glyph, T["fg"], 16)))
            if item.on:
                action.setCheckable(True)
                action.setChecked(True)
            action.triggered.connect(lambda _=False, name=item.action: self.act(name, head))
        popup(head, box)

    def build(self, spec):
        while self.row.count():
            item = self.row.takeAt(0)
            widget = item.widget()
            if widget is not None:     # прячем сразу: deleteLater сработает только в следующем цикле
                widget.hide()
                widget.deleteLater()
        self.buttons, self.drops = {}, {}
        self.groups = []
        self.row.addStretch(1)
        self.groups = []
        lines = [flat(items) for _, items in spec]
        tall = any(line is None for line in lines)      # есть двухрядные группы: лента высокая, с подписями
        box_h = BOX if tall else LINE_BOX
        for (name, items), line in zip(spec, lines):
            group = Group(name, box_h, caption=tall, squeezable=line is not None)
            if line is None:
                for entry in items:
                    group.row.addWidget(self.make(entry))
            else:
                for entry in line:
                    button = self.make(("line",) + entry[1:])
                    group.items.append(button)
                    group.row.addWidget(button)
                group.head = self.make_head(group)
                group.row.addWidget(group.head)
                group.set_level(0)
            self.groups.append(group)
            self.row.addWidget(group, 0, Qt.AlignTop)
        self.row.addStretch(1)
        height = box_h + (LABEL + 2 if tall else 2)
        if height != self.height():
            self.setFixedHeight(height)
            host = self.parentWidget()
            if host is not None and hasattr(host, "arrange"):
                QTimer.singleShot(0, host.arrange)      # окно пересчитает места под новую высоту ленты
        self.fit()
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        fade.finished.connect(lambda: self.setGraphicsEffect(None))
        fade.start()

    def make(self, entry):
        kind = entry[0]
        if kind in ("col", "row"):
            holder = QWidget()
            lay = QVBoxLayout(holder) if kind == "col" else QHBoxLayout(holder)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(2)
            if kind == "col":
                lay.addStretch(1)
            for sub in entry[1]:
                lay.addWidget(self.make(sub))
            if kind == "col":
                lay.addStretch(1)
            return holder
        if kind == "widget":
            return entry[1]
        if kind == "drop":
            _, key, wide, text_of, tip = entry
            item = Drop(wide, text_of, tip)
            item.clicked.connect(lambda _=False, key=key, item=item: self.pick(key, item))
            self.drops[key] = item
            return item
        if kind == "word":
            _, text, action = entry
            item = RButton("word", "", text, tip=f"Функция {text}")
        elif kind == "icon":
            _, glyph, tip, action, keys, bar = entry
            item = RButton("icon", glyph, "", tip=tip, keys=keys or "", bar=bar)
        else:
            _, glyph, text, action, keys, caret = entry
            item = RButton(kind, glyph, text, keys=keys or "", caret=caret)
        item.action = action
        item.clicked.connect(lambda _=False, action=action, item=item: self.act(action, item))
        self.buttons[action] = item
        return item

    def mark(self, states):
        """Подсветить включённые кнопки: {действие: да/нет}."""
        for action, on in states.items():
            if action in self.buttons:
                self.buttons[action].set_on(bool(on))
        for item in self.drops.values():
            item.update()
        for group in self.groups:
            group.refresh()


# --- всплывающие меню ------------------------------------------------------------------------
def menu_style():
    return (f"QMenu {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 16px; padding: 6px; }}"
            f"QMenu::item {{ color: {T['fg']}; padding: 8px 18px 8px 12px; border-radius: 10px; font-size: 13px; }}"
            f"QMenu::item:selected {{ background: {T['soft']}; }}"
            f"QMenu::separator {{ height: 1px; background: {T['line']}; margin: 5px 8px; }}"
            f"QMenu::icon {{ padding-left: 6px; }}")


def popup(anchor, menu):
    menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height() + 6)))
    return menu


def glass_menu(anchor, entries, pick):
    """entries: [(значок или None, подпись, значение)] ; None вместо пункта — разделитель."""
    box = round_menu(QMenu(anchor))
    box.setStyleSheet(menu_style())
    for entry in entries:
        if entry is None:
            box.addSeparator()
            continue
        glyph, text, value = entry
        action = box.addAction(text)
        if glyph:
            action.setIcon(QIcon(glyphs.pixmap(glyph, T["fg"], 16)))
        action.triggered.connect(lambda _=False, value=value: pick(value))
    return popup(anchor, box)


class Swatches(QWidget):
    picked = Signal(str)

    def __init__(self, colours, columns=8):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(10, 8, 10, 10)
        grid.setSpacing(6)
        for i, colour in enumerate(colours):
            dot = _Dot(colour)
            dot.clicked.connect(lambda _=False, colour=colour: self.picked.emit(colour))
            grid.addWidget(dot, i // columns, i % columns)


class _Dot(QAbstractButton):
    def __init__(self, colour):
        super().__init__()
        self.colour = colour
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(colour)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grow = 0 if self.underMouse() else 1.5
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor(self.colour))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(grow + .5, grow + .5, -grow - .5, -grow - .5), 7, 7)


PALETTE = ("#1D1B18", "#5E5850", "#9B9388", "#C93A1B", "#FF5C39", "#F2A13C", "#2F9E6E", "#2F6FD6",
           "#6B5CFF", "#B04CB5", "#FFE48A", "#CDEFD8", "#D6E8FF", "#FFD6DE", "#E6DFF8", "#FFFFFF")


def palette_menu(anchor, title, pick, extra=None):
    """Палитра цветов; extra — (подпись, значение) для пункта под ней, например «Без цвета»."""
    box = round_menu(QMenu(anchor))
    box.setStyleSheet(menu_style())
    head = QLabel(title)
    head.setFont(font(11, True))
    head.setStyleSheet(f"color: {T['mu']}; padding: 6px 12px 0 12px; background: transparent;")
    holder = QWidgetAction(box)
    holder.setDefaultWidget(head)
    box.addAction(holder)
    swatches = Swatches(PALETTE)
    swatches.picked.connect(lambda colour: (box.close(), pick(colour)))
    action = QWidgetAction(box)
    action.setDefaultWidget(swatches)
    box.addAction(action)
    if extra:
        box.addSeparator()
        box.addAction(extra[0]).triggered.connect(lambda _=False: pick(extra[1]))
    return popup(anchor, box)


class _Cells(QWidget):
    """Выбор размера таблицы: наведи на клетку и нажми."""
    picked = Signal(int, int)

    def __init__(self, columns=8, rows=6):
        super().__init__()
        self.columns, self.rows, self.at = columns, rows, (0, 0)
        self.setMouseTracking(True)
        self.setFixedSize(12 + columns * 22, 34 + rows * 22)
        self.setCursor(Qt.PointingHandCursor)

    def cell(self, pos):
        c, r = int((pos.x() - 6) // 22), int((pos.y() - 6) // 22)
        return max(0, min(self.columns - 1, c)), max(0, min(self.rows - 1, r))

    def mouseMoveEvent(self, event):
        self.at = self.cell(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        c, r = self.cell(event.position())
        self.picked.emit(r + 1, c + 1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for r in range(self.rows):
            for c in range(self.columns):
                on = c <= self.at[0] and r <= self.at[1]
                tone = QColor(T["ac"])
                tone.setAlpha(90)
                p.setPen(QPen(QColor(T["line"]), 1))
                p.setBrush(tone if on else QColor(T["soft"]))
                p.drawRoundedRect(QRectF(6 + c * 22, 6 + r * 22, 18, 18), 4, 4)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(0, self.height() - 26, self.width(), 22), Qt.AlignCenter,
                   f"{self.at[0] + 1} × {self.at[1] + 1}")


def table_menu(anchor, pick):
    box = round_menu(QMenu(anchor))
    box.setStyleSheet(menu_style())
    cells = _Cells()
    cells.picked.connect(lambda rows, columns: (box.close(), pick(rows, columns)))
    action = QWidgetAction(box)
    action.setDefaultWidget(cells)
    box.addAction(action)
    return popup(anchor, box)


class _Chars(QWidget):
    picked = Signal(str)

    def __init__(self, chars, columns=8):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        for i, char in enumerate(chars):
            item = RButton("word", "", char, tip=char)
            item.setFixedSize(32, 32)
            item.setFont(font(16, False))
            item.clicked.connect(lambda _=False, char=char: self.picked.emit(char))
            grid.addWidget(item, i // columns, i % columns)


def chars_menu(anchor, chars, pick):
    box = round_menu(QMenu(anchor))
    box.setStyleSheet(menu_style())
    grid = _Chars(chars)
    grid.picked.connect(lambda char: (box.close(), pick(char)))
    action = QWidgetAction(box)
    action.setDefaultWidget(grid)
    box.addAction(action)
    return popup(anchor, box)
