"""Страница «Диктовка везде»: слева тренажёр с большой клавишей, справа настройки."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QAbstractButton, QFrame, QScrollArea, QVBoxLayout, QWidget

from .. import stats
from ..llm import hear
from ..llm import store as model_store
from ..parts import font
from ..showcase import glass_lens
from ..studio import TOP, FullPage
from ..toolparts import heading, painter
from ..voiceparts import badge, fill, flat, violet
from ..widgets import T
from . import keys, overlay
from .service import SAMPLE

SHOWN = ("dictate_view", "dictate_appear")  # их выбор сразу показывается
NOTE = ("Работает в любом окне, пока запущен LOVI. Внутри LOVI AI клавиша включает обычную "
        "диктовку чата. Пароли и поля, куда нельзя печатать, программа не видит: текст уйдёт "
        "туда, где мигает курсор.")


SIDE = 22
LEFT = 350
SHORT = {"Ctrl + Alt + Пробел": "Ctrl+Alt+Пробел", "Круг в капсулу": "Круг"}


def plain(size):
    face = font(size, False)
    face.setWeight(QFont.Medium)
    return face


class Chips(QWidget):
    """Выбор одного из нескольких: мягкая капсула, выбранное под матовой линзой."""
    changed = Signal(str)

    def __init__(self, options, current, room=462):
        super().__init__()
        self.room = room
        self.options = [(key, SHORT.get(text, text)) for key, text in options]
        self.current = current
        self.lay_out()
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def lay_out(self):
        metrics = QFontMetricsF(plain(13))
        self.rects, x, y, wide = [], 4, 4, 0
        for _, text in self.options:
            w = round(metrics.horizontalAdvance(text)) + 24
            if x + w + 4 > self.room and x > 4:
                x, y = 4, y + 36
            self.rects.append(QRectF(x, y, w, 32))
            x += w + 4
            wide = max(wide, x)
        self.setFixedSize(wide, y + 36)
        self.update()

    def pick(self, index):
        key = self.options[index % len(self.options)][0]
        self.current = key
        self.setAccessibleName(dict(self.options)[key])
        self.update()
        self.changed.emit(key)

    def mousePressEvent(self, event):
        for i, rect in enumerate(self.rects):
            if event.button() == Qt.LeftButton and rect.contains(event.position()):
                self.pick(i)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        keys_ = [key for key, _ in self.options]
        self.pick((keys_.index(self.current) if self.current in keys_ else 0) + step)

    def is_on(self, key):
        return key == self.current

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(fill())
        radius = min(self.height() / 2, 22)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius, radius)
        p.setFont(plain(13))
        for (key, text), rect in zip(self.options, self.rects):
            on = self.is_on(key)
            if on:
                glass_lens(p, rect, 16)
            p.setPen(QColor(T["fg" if on else "mu"]))
            p.drawText(rect, Qt.AlignCenter, text)


class KeyChips(Chips):
    """Клавиша запуска: готовые сочетания и «Своё…» — нажми его и затем свои клавиши."""
    recording = Signal(bool)

    def __init__(self, current):
        super().__init__(self.choices(current), current)
        self.listening = False
        self.setFocusPolicy(Qt.StrongFocus)

    @staticmethod
    def choices(current):
        own = keys.custom(current)
        return [(k, v[0]) for k, v in keys.COMBOS.items()] + [("record", own[0] if own else "Своё…")]

    def labels(self, word=None):
        self.options = [(k, SHORT.get(t, t)) for k, t in self.choices(self.current)]
        if word:
            self.options[-1] = ("record", word)
        self.lay_out()

    def pick(self, index):
        key = self.options[index % len(self.options)][0]
        if key != "record":
            self.stop_listening()
            return super().pick(index)
        self.listening = True
        self.labels("\u2002 Нажми клавиши…")
        self.setFocus()
        self.recording.emit(True)

    def stop_listening(self):
        if self.listening:
            self.listening = False
            self.labels()
            self.recording.emit(False)

    def focusOutEvent(self, event):
        self.stop_listening()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if not self.listening:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key_Escape:
            return self.stop_listening()
        combo = keys.from_qt(event.key(), event.modifiers(), sys.platform == "darwin")
        if combo:
            self.listening = False
            self.current = combo
            self.labels()
            self.recording.emit(False)
            self.changed.emit(combo)
        elif event.key() not in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta):
            self.setToolTip("Нужно Ctrl, Alt, Shift или Win плюс буква, цифра или пробел; F1–F24 можно одну")
            self.labels("Ещё раз…")

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.listening:   # мигающая точка записи у «Нажми клавиши…»
            p = painter(self)
            rect = self.rects[-1]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(rect.left() + 14, rect.center().y()), 3.5, 3.5)

    def is_on(self, key):
        return key == self.current or (key == "record" and (self.listening or bool(keys.custom(self.current))))


class Views(QWidget):
    """Три маленьких экрана: как выглядит, пока слушаю."""
    changed = Signal(str)
    NAMES = (("plaque", "Плашка"), ("edges", "Края экрана"), ("aurora", "Аврора"))

    def __init__(self, current):
        super().__init__()
        self.current = current
        self.setFixedSize(332, 82)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Что видно, пока слушаю")

    def pick(self, index):
        self.current = self.NAMES[index % 3][0]
        self.update()
        self.changed.emit(self.current)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pick(min(int(event.position().x() // 114), 2))

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        self.pick([k for k, _ in self.NAMES].index(self.current) + step)

    def paintEvent(self, _):
        p = painter(self)
        accent = QColor(T["ac"])
        clear = QColor(accent)
        clear.setAlpha(0)
        for i, (key, text) in enumerate(self.NAMES):
            box = QRectF(i * 114 + 1, 1, 102, 60)
            shape = QPainterPath()
            shape.addRoundedRect(box, 14, 14)
            p.fillPath(shape, fill())
            p.save()
            p.setClipPath(shape)
            p.setPen(Qt.NoPen)
            if key == "plaque":
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(box.x() + 28, box.bottom() - 21, 46, 12), 6, 6)
            elif key == "edges":
                for width, alpha in ((16, 40), (10, 60), (5, 90)):
                    ink = QColor(accent)
                    ink.setAlpha(alpha)
                    p.setPen(QPen(ink, width))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(box, 14, 14)
            else:
                for share, colour in ((.1, accent), (.9, accent), (.5, QColor(violet()))):
                    center = QPointF(box.x() + share * box.width(), box.top() - 4)
                    glow = QRadialGradient(center, 50)
                    ink = QColor(colour)
                    ink.setAlpha(200)
                    glow.setColorAt(0, ink)
                    ink.setAlpha(0)
                    glow.setColorAt(1, ink)
                    p.fillRect(box, glow)
            p.restore()
            on = key == self.current
            if on:
                p.setPen(QPen(accent, 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawPath(shape)
            p.setFont(plain(11))
            p.setPen(QColor(T["fg" if on else "mu"]))
            p.drawText(QRectF(box.x(), 64, box.width(), 18), Qt.AlignCenter, text)


class Card(QWidget):
    """Плашка настроек: иллюстрация, название, пояснение и выбор под ними."""

    def __init__(self, glyph, title, hint, *items):
        super().__init__()
        self.glyph, self.title, self.hint = glyph, title, hint
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 66, 16, 14)
        column.setSpacing(8)
        for item in items:
            column.addWidget(item, 0, Qt.AlignLeft)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24)
        p.drawImage(QRectF(14, 12, 43, 43), badge(self.glyph))
        p.setFont(heading(14))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(68, 16, self.width() - 80, 20), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(68, 36, self.width() - 80, 16), Qt.AlignLeft | Qt.AlignVCenter, self.hint)


class Toggle(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Диктовка везде включена")

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["fg"]), 1) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac" if self.isChecked() else "soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)
        p.setPen(Qt.NoPen)
        x = 21 if self.isChecked() else 3
        p.setBrush(QColor(29, 20, 10, 50))
        p.drawEllipse(QRectF(x, 5, 22, 22))
        p.setBrush(QColor("#FFFDF9"))
        p.drawEllipse(QRectF(x, 3, 22, 22))


class Keycaps(QWidget):
    """Большие клавиши выбранного сочетания: зажми мышкой и увидишь, как всё будет."""
    pressed = Signal()
    released = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.names, self.down = [], False
        self.setFixedHeight(72)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Зажми, чтобы попробовать")

    def show_combo(self, text):
        self.names = [name.strip() for name in text.split("+")]
        self.update()

    def hold(self, on):
        self.down = on
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.hold(True)
            self.pressed.emit()

    def mouseReleaseEvent(self, _):
        if self.down:
            self.hold(False)
            self.released.emit()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(heading(17))
        metrics = QFontMetricsF(p.font())
        widths = [max(70, metrics.horizontalAdvance(name) + 40) for name in self.names]
        gap = 10
        if sum(widths) + gap * (len(widths) - 1) > self.width():
            p.setFont(heading(14))
            metrics = QFontMetricsF(p.font())
            widths = [max(52, metrics.horizontalAdvance(name) + 24) for name in self.names]
        x = (self.width() - sum(widths) - gap * (len(widths) - 1)) / 2
        for name, wide in zip(self.names, widths):
            top = 6 if self.down else 1
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac" if self.down else "line"]))
            p.drawRoundedRect(QRectF(x, top + (2 if self.down else 7), wide, 58), 16, 16)
            p.setPen(QPen(QColor(T["ac" if self.down else "line"]), 1))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(x, top, wide, 58), 16, 16)
            p.setPen(QColor(T["ac" if self.down else "fg"]))
            p.drawText(QRectF(x, top, wide, 58), Qt.AlignCenter, name)
            x += wide + gap


class Stage(QWidget):
    """Живой пример: окно с заметкой, плашка и ввод слов с выбранными настройками."""

    def __init__(self, service, parent):
        super().__init__(parent)
        self.service, self.typed, self.words, self.run, self.total = service, [], [], 0, 1
        self.screen = overlay.Overlay(self)

    def resizeEvent(self, _):
        self.screen.setGeometry(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 24, 24)
        self.screen.setMask(QRegion(shape.toFillPolygon().toPolygon()))   # свечение не вылезает за углы

    def hideEvent(self, _):
        self.run += 1
        self.screen.leave()

    def spots(self):
        """Где стоит каждое слово заметки; последнее место — курсор."""
        metrics = QFontMetricsF(plain(15))
        left, right = 40.0, self.width() - 40.0
        x, y, places = left + metrics.horizontalAdvance("Заметка: "), 80.0, []
        for word in [*self.typed, ""]:
            wide = metrics.horizontalAdvance(word + " ")
            if x + wide > right and x > left:
                x, y = left, y + 24
            places.append(QPointF(x, y))
            x += wide
        return places

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        places = self.spots()
        box = QRectF(20, 18, self.width() - 40, max(120, places[-1].y() + 6))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 16, 16)
        p.setBrush(QColor(T["line"]))
        for i in range(3):
            p.drawEllipse(QPointF(box.left() + 20 + i * 15, box.top() + 18), 4.5, 4.5)
        p.setFont(plain(15))
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(40, 80), "Заметка:")
        p.setPen(QColor(T["fg"]))
        for word, spot in zip(self.typed, places):
            p.drawText(spot, word)

    def begin(self):
        self.run += 1
        screen, service = self.screen, self.service
        self.typed, self.words = [], []
        screen.view, screen.appear = service.get("dictate_view"), service.get("dictate_appear")
        screen.begin()
        self.update()

    def release(self):
        mine = self.run
        self.screen.work()

        def start():
            if mine == self.run:
                self.words = SAMPLE.split(" ")[:8]
                self.total = len(self.words)
                self.screen.typing()
                self.next(mine)

        QTimer.singleShot(350, start)

    def play(self):
        """Сам себе показал: «нажал», подержал, отпустил."""
        self.begin()
        mine = self.run
        QTimer.singleShot(1500, lambda: mine == self.run and self.release())

    def next(self, mine):
        """Фраза встаёт целиком, как при обычном системном вводе, без анимации."""
        if mine != self.run:
            return
        self.typed, self.words = self.words, []
        self.update()
        QTimer.singleShot(500, lambda: mine == self.run and self.screen.leave())


class Pill(QAbstractButton):
    """«На весь экран»: тихая капсула со значком."""

    def __init__(self, text, parent):
        super().__init__(parent)
        self.setText(text)
        self.setFixedSize(round(QFontMetricsF(plain(13)).horizontalAdvance(text)) + 56, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.underMouse() else fill())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 19.5, 19.5)
        p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):   # четыре уголка «на весь экран»
            x, y = 18 + dx * 13, 14 + dy * 12
            p.drawLine(QPointF(x, y), QPointF(x + (-4 if dx else 4), y))
            p.drawLine(QPointF(x, y), QPointF(x, y + (-4 if dy else 4)))
        p.setFont(plain(13))
        p.drawText(QRectF(40, 0, self.width() - 40, 40), Qt.AlignLeft | Qt.AlignVCenter, self.text())


class DictatePage(FullPage):
    key, title, empty = "dictate", "Диктовка везде", ""
    want, least = (900, 760), (900, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.service = box.host.dictate
        self.note_text = ""
        self.build()
        self.arrange()

    def choose(self, name, key):
        self.service.put(name, key)
        self.service.apply()
        if name == "dictate_key":
            self.keycaps.show_combo(keys.label(key))
            self.sync()
        if name in SHOWN:
            self.stage.play()

    def key_chips(self):
        item = KeyChips(self.service.get("dictate_key"))
        item.changed.connect(lambda key: self.choose("dictate_key", key))
        item.recording.connect(self.recording)
        return item

    def recording(self, on):
        """Пока пишем своё сочетание, старое не срабатывает и не печатает в чужие окна."""
        if on:
            self.service.hotkey.stop()
            self.note_text = "Нажми своё сочетание: Ctrl, Alt, Shift или Win плюс клавиша · Esc — отмена"
            return self.update()
        if self.service.get("dictate_on"):
            self.service.hotkey.start()
        self.sync()

    def chips(self, name, options):
        item = Chips(options, self.service.get(name))
        item.changed.connect(lambda key: self.choose(name, key))
        return item

    def build(self):
        self.power = Toggle(self)
        self.power.setChecked(bool(self.service.get("dictate_on")))
        self.power.toggled.connect(self.toggle)
        self.stage = Stage(self.service, self)
        self.keycaps = Keycaps(self)
        self.keycaps.show_combo(keys.label(self.service.get("dictate_key")))
        self.keycaps.pressed.connect(self.stage.begin)
        self.keycaps.released.connect(self.stage.release)
        self.full_btn = Pill("На весь экран", self)
        self.full_btn.setToolTip("Показать на всём экране, ничего не печатая\n\n" + NOTE)
        self.full_btn.clicked.connect(lambda _=False: self.service.demo())

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        holder = QWidget()
        stack = QVBoxLayout(holder)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(12)
        views = Views(self.service.get("dictate_view"))
        views.changed.connect(lambda key: self.choose("dictate_view", key))
        appear = self.chips("dictate_appear", overlay.APPEARS)
        appear.setToolTip("Как появляется плашка: только для вида «Плашка»")
        stack.addWidget(Card("keyboard", "Запуск", "клавиша и режим",
                             self.key_chips(),
                             self.chips("dictate_mode", [("hold", "Держать"), ("tap", "Нажать")])))
        stack.addWidget(Card("eye", "Что видно", "пока слушаю", views, appear))
        stack.addStretch()
        self.scroll.setWidget(holder)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(400, self, lambda: self.isVisible() and self.stage.play())

    def toggle(self, on):
        stats.track("tool.dictate")
        self.service.enable(on)
        self.sync()

    def sync(self):
        on = bool(self.service.get("dictate_on"))
        model = bool(model_store.Store(self.window_settings().get("llm_folder") or None).path(hear.KEY))
        if not on:
            text = "Включи, чтобы говорить в любом окне"
        elif not self.service.hotkey.working:
            text = ("Клавиша не слушается: включи LOVI Studio в «Универсальный доступ»"
                    if sys.platform == "darwin" else
                    "Клавиша не слушается: похоже, её заняла другая программа, выбери другую")
        elif not model:
            text = "Не хватает модели речи: зажми клавишу, и я предложу скачать её"
        else:
            text = "Готова: " + keys.label(self.service.get("dictate_key"))
        self.note_text = text
        self.update()

    def window_settings(self):
        return self.box.host.settings

    def arrange(self):
        if not hasattr(self, "scroll"):
            return
        w, h = self.width(), self.height()
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                    "border-radius: 20px; }")
        self.nav_btn.adjustSize()
        self.nav_btn.setGeometry(w - SIDE - self.nav_btn.width(), TOP, self.nav_btn.width(), 40)
        top, foot = TOP + 56, h - 20 - 40
        self.left_card = QRectF(SIDE, top, LEFT, foot - 12 - top)
        x, wide = SIDE + 16, LEFT - 32
        bottom = round(self.left_card.bottom())
        self.power.move(x, top + 20)
        self.keycaps.setGeometry(x, bottom - 108, wide, 72)
        self.stage.setGeometry(x, top + 66, wide, max(bottom - 122 - top - 66, 120))
        self.scroll.setGeometry(SIDE + LEFT + 12, top, w - 2 * SIDE - LEFT - 12, foot - 12 - top)
        self.full_btn.move(w - SIDE - self.full_btn.width(), foot)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(SIDE + 52, TOP - 1, 400, 26), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(plain(11))
        p.drawText(QRectF(SIDE + 52, TOP + 25, 400, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   self.status())
        if not hasattr(self, "left_card"):
            return
        box = self.left_card
        flat(p, box, 24)
        p.setFont(heading(14))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(box.x() + 74, box.y() + 14, 260, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   "Диктовка включена" if self.power.isChecked() else "Диктовка выключена")
        p.setFont(plain(10))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(box.x() + 74, box.y() + 34, LEFT - 90, 30),
                   Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.note_text)
        p.setFont(plain(11))
        p.drawText(QRectF(box.x(), box.bottom() - 30, box.width(), 18), Qt.AlignCenter,
                   "Зажми клавишу здесь и попробуй")
        p.drawText(QRectF(SIDE, self.full_btn.y(), self.full_btn.x() - SIDE - 12, 40),
                   Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
                   "Работает в любом окне, пока запущен LOVI. Текст уйдёт туда, где мигает курсор.")

    def status(self):
        return "Говори в любое поле: клавиша, голос, текст"

    def refresh(self):
        super().refresh()
        if hasattr(self, "scroll"):
            self.sync()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass
