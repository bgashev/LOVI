"""«Иней»: лишние инструменты убирают с витрины.

Глазик справа открывает все инструменты разом. Нажатие затягивает карточку инеем (размытие и глазик),
«Готово» оставляет на витрине только своё. Убрать не значит выключить: горячие клавиши и фоновая работа
остаются, а поиск находит и убранное."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QFrame, QScrollArea, QWidget

from . import tips
from .home import Lively, dark_theme, draw_thing, mix
from .hotkey import art
from .mosaic import gaussian
from .parts import font
from .toolparts import heading
from .widgets import T, corner, reduced_motion, window_shape

KEY = "hidden_tools"
CARD_HIGH, GAP, LABEL, SIDE = 46, 6, 20, 20
WIDE_LEAST = 168        # уже этого карточку не делаем: названия перестают помещаться
BLUR = 7.5              # размытие значка под инеем, в точках картинки (она втрое крупнее)
MELT = 650              # мс на заморозку и на разморозку
FEATHER = 30            # мягкий край расходящегося инея


def veil(colour, alpha):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


_blurred = {}


def frosted_thing(key):
    """Значок инструмента подо льдом: выцветший и размытый. Поле 26×26 с полями по 8 на размытие."""
    mark = (key, T["card"], T["ac"])
    if mark not in _blurred:
        image = QImage(126, 126, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        draw_thing(p, key, QRectF(24, 24, 78, 78))
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        p.fillRect(image.rect(), veil("#9aa8c4", .7))
        p.end()
        _blurred[mark] = gaussian(image, BLUR)
    return _blurred[mark]


class Chip(Lively):
    """Инструмент в режиме «что оставить»: нажал — затянуло инеем, нажал ещё — растаяло."""

    def __init__(self, key, name, parent):
        super().__init__(key, name, parent)
        self.iced, self.ice = False, 0.0
        self.spot = QPointF()            # откуда расходится иней
        self.run = QVariantAnimation(self)
        self.run.setDuration(MELT)
        self.run.setEasingCurve(QEasingCurve.InOutSine)   # ровно в обе стороны: таяние видно так же, как заморозку
        self.run.valueChanged.connect(self.freeze)

    def freeze(self, value):
        self.ice = float(value)
        self.update()

    def set_iced(self, on, smooth=True):
        self.iced = on
        self.setAccessibleDescription("Убран с витрины" if on else "")
        self.setToolTip(f"{self.name}: вернуть" if on else f"{self.name}: убрать")
        self.run.stop()
        if smooth and self.isVisible() and not reduced_motion():
            self.run.setStartValue(self.ice)
            self.run.setEndValue(1.0 if on else 0.0)
            self.run.start()
        else:
            self.freeze(1.0 if on else 0.0)

    def mousePressEvent(self, event):
        self.spot = event.position()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        self.spot = QPointF(self.rect().center())
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(event)

    def frost_layer(self, shape, ground, icon, k, dark):
        """Иней отдельным слоем: его край растворяется, а не режет карточку ножом."""
        ratio = self.devicePixelRatioF()
        layer = QImage(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio),
                       QImage.Format_ARGB32_Premultiplied)
        layer.setDevicePixelRatio(ratio)
        layer.fill(Qt.transparent)
        p = QPainter(layer)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setClipPath(shape)
        p.fillPath(shape, ground)                       # прячем чёткий значок, поверх — размытый
        p.setOpacity(.75)
        p.drawImage(icon.adjusted(-8, -8, 8, 8), frosted_thing(self.key))
        p.setOpacity(1.0)
        box = shape.boundingRect()
        tint = "#d6e8ff" if dark else "#7896d2"
        haze = QLinearGradient(box.topLeft(), box.bottomRight())
        haze.setColorAt(0, veil(tint, .22))
        haze.setColorAt(.45, veil(tint, .07))
        haze.setColorAt(1, veil(tint, .17))
        p.fillPath(shape, haze)
        p.setBrush(Qt.NoBrush)
        for inset, alpha in ((1, .22), (3, .10), (5, .05)):   # мягкий светлый край стекла
            p.setPen(QPen(veil(tint, alpha), 2))
            p.drawRoundedRect(box.adjusted(inset, inset, -inset, -inset), 16 - inset, 16 - inset)
        p.setPen(QPen(veil(tint, .5), 1))
        p.drawPath(shape)
        if k < 1:
            far = math.hypot(max(self.spot.x(), self.width() - self.spot.x()),
                             max(self.spot.y(), self.height() - self.spot.y()))
            radius = max(1.0, (far + FEATHER) * k)
            mask = QRadialGradient(self.spot, radius)
            mask.setColorAt(0, QColor(0, 0, 0, 255))
            mask.setColorAt(max(0.0, 1 - FEATHER / radius), QColor(0, 0, 0, 255))
            mask.setColorAt(1, QColor(0, 0, 0, 0))
            p.setClipping(False)
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.fillRect(QRectF(self.rect()), mask)
        p.end()
        return layer

    def paintEvent(self, _):
        p = self.canvas()
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        shape = QPainterPath()
        shape.addRoundedRect(box, 16, 16)
        glow = max(0.0, min(1.0, self.glow))
        ground = mix(T["card"], T["ac"], .07 * glow)
        p.fillPath(shape, ground)
        icon = QRectF(11, self.height() / 2 - 13, 26, 26)
        draw_thing(p, self.key, icon)
        k = max(0.0, min(1.0, self.ice))
        dark = dark_theme()
        if k > 0:
            p.setOpacity(min(1.0, k * 2.5))     # в начале и в конце иней ещё и проявляется, без щелчка
            p.drawImage(QPointF(0, 0), self.frost_layer(shape, ground, icon, k, dark))
            p.setOpacity(1.0)
        ink = mix(T["fg"], "#cfdcf2" if dark else "#5d6f8f", k)
        room = self.width() - 46 - (30 if self.iced else 8)
        p.setFont(font(12, True))
        p.setPen(ink)
        short = p.fontMetrics().elidedText(self.name, Qt.ElideRight, int(room))
        p.drawText(QRectF(44, 0, room, self.height()), Qt.AlignLeft | Qt.AlignVCenter, short)
        if k > .02:
            p.setOpacity(k)
            mid = QRectF(self.width() - 19, self.height() / 2, 0, 0)
            art.sign(p, "eye", art.around(mid, 8), ink.name(), 1.9)
            p.setOpacity(1.0)
        if self.keyed:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawPath(shape)
        p.end()


class EyeKey(Lively):
    """Круглая кнопка с глазиком справа вверху витрины."""

    def __init__(self, parent):
        super().__init__("frost", "Убрать лишнее", parent)
        self.setFixedSize(36, 36)
        self.setToolTip("Убрать лишнее")
        tips.own(self)

    def paintEvent(self, _):
        p = self.canvas()
        glow = max(0.0, min(1.0, self.glow))
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["soft"], glow))
        p.drawEllipse(QRectF(self.rect()))
        art.sign(p, "eyeon", art.around(QRectF(18, 18, 0, 0), 9), T["fg" if glow > .5 else "mu"], 2.0)
        if self.keyed:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.end()


class Done(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(132, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Готово")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac2" if self.underMouse() else "ac"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 19, 19)
        p.setFont(font(13, True))
        p.setPen(QColor(T.get("on", "#FFFFFF")))
        p.drawText(self.rect(), Qt.AlignCenter, "Готово")
        p.end()


class Shelves(QWidget):
    """Карточки по разделам внутри прокрутки (на низком окне всё сразу не помещается)."""

    def __init__(self, groups, names, pick):
        super().__init__()
        self.rows, self.chips = [], {}
        for title, keys in groups:
            row = []
            for key in keys:
                chip = Chip(key, names[key], self)
                chip.clicked.connect(lambda _=False, key=key: pick(key))
                self.chips[key] = chip
                row.append(chip)
            self.rows.append((title, row))
        self.labels = []

    def arrange(self, wide):
        across = max(2, min(6, (wide - 2 * SIDE + GAP) // (WIDE_LEAST + GAP)))
        each = min(196, (wide - 2 * SIDE - GAP * (across - 1)) // across)
        left = (wide - each * across - GAP * (across - 1)) // 2
        y, self.labels = 0, []
        for title, row in self.rows:
            self.labels.append((title, left + 4, y))
            y += LABEL
            for i, chip in enumerate(row):
                chip.setGeometry(left + (i % across) * (each + GAP), y + (i // across) * (CARD_HIGH + GAP), each, CARD_HIGH)
            y += math.ceil(len(row) / across) * (CARD_HIGH + GAP)
        self.update()
        return y

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(font(11, True))
        p.setPen(QColor(T["mu"]))
        for title, x, y in self.labels:
            p.drawText(QRectF(x, y, 200, LABEL - 4), Qt.AlignLeft | Qt.AlignVCenter, title.upper())
        p.end()


class Sheet(QWidget):
    """«Что оставить на полке?» поверх витрины."""

    HEAD = 56      # заголовок начинается под шапкой окна: там вкладки «LOVI AI / Инструменты»
    TOP = HEAD + 70

    def __init__(self, parent, groups, names, pick, done):
        super().__init__(parent)
        self.count = 0
        self.shelves = Shelves(groups, names, pick)
        self.area = QScrollArea(self)
        self.area.setWidget(self.shelves)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # крутится колесом, полосы нет
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.done = Done(self)
        self.done.clicked.connect(lambda _=False: done())
        self.hide()

    def resizeEvent(self, _):
        wide, high = self.width(), self.height()
        need = self.shelves.arrange(wide)
        room = high - self.TOP - 70
        self.shelves.setFixedSize(wide, need)
        self.area.setGeometry(0, self.TOP, wide, max(40, min(room, need)))
        self.done.move((wide - self.done.width()) // 2, min(high - 56, self.TOP + need + 14))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.fillPath(window_shape(self.rect(), corner(self)), QColor(T["bg"]))
        p.setFont(heading(22))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, self.HEAD, self.width(), 34), Qt.AlignCenter, "Что оставить на полке?")
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        hint = f"Под инеем: {self.count}. Поиск их всё равно найдёт" if self.count else "Нажми на то, чем не пользуешься"
        p.drawText(QRectF(0, self.HEAD + 36, self.width(), 20), Qt.AlignCenter, hint)
        p.end()


class Frost:
    """Что убрано с витрины и сам режим выбора."""

    def __init__(self, box, groups):
        """groups — [(название раздела, ключи инструментов)]; инструмент показываем в первом, где он есть."""
        self.box = box
        names = {card.key: card.name for card in box.cards if not card.soon}
        seen, self.groups = set(), []
        for title, keys in groups:
            fresh = [k for k in keys if k in names and k not in seen]
            seen.update(fresh)
            if fresh:
                self.groups.append((title, fresh))
        self.names, self.known = names, seen
        self.eye = EyeKey(box)
        self.eye.clicked.connect(lambda _=False: self.open())
        self.eye.hide()
        self.sheet = None                # строим при первом нажатии: запуск не тяжелеет

    def keys(self):
        kept = self.box.host.settings.get(KEY)
        return [k for k in kept if k in self.known] if isinstance(kept, list) else []

    def hidden(self, key):
        return key in self.keys()

    def save(self, keys):
        self.box.host.set_option(KEY, list(keys))

    def hide(self, key):
        """Убрать один инструмент (правая кнопка по карточке)."""
        if key not in self.known or self.hidden(key):
            return
        self.save([*self.keys(), key])
        self.box.pins.remove(key)
        self.box.arrange()
        self.box.say(f"{self.names[key]} под инеем. Вернуть: глазик справа")
        self.box.update()

    def thaw(self, key):
        if self.hidden(key):
            self.save([k for k in self.keys() if k != key])
            self.box.arrange()
            self.box.update()

    def showing(self):
        return self.sheet is not None and not self.sheet.isHidden()

    def open(self):
        if self.sheet is None:
            self.sheet = Sheet(self.box, self.groups, self.names, self.pick, self.close)
        away = self.keys()
        for key, chip in self.sheet.shelves.chips.items():
            chip.set_iced(key in away, smooth=False)
        self.sheet.count = len(away)
        self.sheet.area.verticalScrollBar().setValue(0)
        self.sheet.setGeometry(self.box.rect())
        self.sheet.show()
        self.sheet.raise_()
        self.sheet.setFocus()
        self.box.snow.update()

    def pick(self, key):
        away = self.keys()
        away.remove(key) if key in away else away.append(key)
        self.save(away)
        self.sheet.shelves.chips[key].set_iced(key in away)
        self.sheet.count = len(away)
        self.sheet.update()

    def close(self, show=True):
        """«Готово», Esc или уход с витрины. show=False — следом откроется инструмент, витрину не поднимаем."""
        if not self.showing():
            return
        self.sheet.hide()
        for key in self.keys():          # убранное снимаем и с полки; передумал до «Готово» — осталось закреплённым
            if key in self.box.pins.names():
                self.box.pins.remove(key)
        if show:
            self.box.arrange()
            self.box.update()
            self.box.rise()
            self.box.setFocus()

    def place(self, showcase):
        """Кнопка и шторка после раскладки витрины."""
        self.eye.setVisible(showcase)
        if showcase:
            self.eye.move(self.box.width() - SIDE - 44, 60)
            self.eye.raise_()
        if self.showing():
            self.sheet.setGeometry(self.box.rect())
            self.sheet.raise_()
