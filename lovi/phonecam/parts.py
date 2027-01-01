"""Детали «Видоискателя»: картинка на карточке, зум поверх неё, экран ожидания и кнопка записи."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ..loader import card
from ..parts import font
from ..screenrec.keys import ring
from ..screenrec.tiles import icon
from ..showcase import glass
from ..toolparts import painter
from ..touchpad.page import Code
from ..typeface import DISPLAY
from ..viewers.sheet import pill
from ..widgets import T, reduced_motion

ZOOMS = (.5, 1.0, 2.0, 5.0)
FRAMES = {1: 9 / 16, 2: 1.0}  # рамка для будущей обрезки: 9:16 и квадрат
EDGE = 6  # поле под тень карточки


def fit(image, box):
    scale = min(box.width() / image.width(), box.height() / image.height())
    wide, high = image.width() * scale, image.height() * scale
    return QRectF(box.center().x() - wide / 2, box.center().y() - high / 2, wide, high)


def clock(seconds):
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    text = f"{rest // 60}:{rest % 60:02d}"
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else text


class ZoomBar(QWidget):
    """Тёмное стекло на картинке: кратности и фонарик. Показывает только то, что умеет телефон."""
    zoomed = Signal(float)
    torched = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.steps, self.torch, self.zoom, self.on = [], False, 1.0, False
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Зум и фонарик телефона")
        self.hide()

    def show_caps(self, caps, zoom, torch_on):
        span = caps.get("zoom")
        steps = [z for z in ZOOMS if span and span[0] - .01 <= z <= span[1] + .01]
        self.steps = steps if len(steps) > 1 else []
        self.torch, self.zoom, self.on = bool(caps.get("torch")), zoom, torch_on
        cells = len(self.steps) + self.torch
        self.resize(10 + cells * 42 + (9 if self.steps and self.torch else 0), 44)
        self.update()
        return bool(cells)

    def cells(self):
        x = 5.0
        for step in self.steps:
            yield step, QRectF(x, 5, 42, 34)
            x += 42
        if self.torch:
            yield "torch", QRectF(x + (9 if self.steps else 0), 5, 42, 34)

    def mousePressEvent(self, event):
        for key, box in self.cells():
            if box.contains(event.position()):
                if key == "torch":
                    self.torched.emit(not self.on)
                else:
                    self.zoomed.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1))
        p.setBrush(QColor(20, 18, 16, 170))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)
        p.setFont(font(13))
        for key, box in self.cells():
            lit = self.on if key == "torch" else abs(key - self.zoom) < .01
            if lit:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#FFD266" if key == "torch" else "#FFFDF9"))
                p.drawRoundedRect(box, 17, 17)
            ink = "#1D1B18" if lit else "#FFFFFF"
            if key == "torch":
                icon(p, "bolt", box.center(), ink, 18)
            else:
                p.setPen(QColor(ink))
                p.drawText(box, Qt.AlignCenter, f"{key:g}×")


class RecordButton(QAbstractButton):
    """Коралловая «Записать»; во время записи показывает время."""

    def __init__(self, slot):
        super().__init__()
        self.running = False
        self.setFixedSize(148, 44)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.show_state(False, "Записать")
        self.clicked.connect(lambda _=False: slot())

    def show_state(self, running, text):
        self.running = running
        self.setText(text)
        tip = "Остановить запись" if running else "Записать на компьютер"
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .5)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2"] if self.underMouse() else T["ac"]))
        p.drawRoundedRect(box, 22, 22)
        p.setFont(font(15))
        words = p.fontMetrics().horizontalAdvance(self.text())
        left = box.center().x() - (words + 22) / 2
        p.setBrush(QColor("#FFFFFF"))
        dot = QRectF(left, box.center().y() - 6, 12, 12)
        p.drawRoundedRect(dot, 3 if self.running else 6, 3 if self.running else 6)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(left + 22, 0, words + 4, self.height()), Qt.AlignVCenter, self.text())
        if self.hasFocus():
            ring(p, box, 22)


class Step(QWidget):
    """Этап подключения: стеклянная иллюстрация, что сделать и пояснение."""

    def __init__(self, key, title, note):
        super().__init__()
        self.key, self.title, self.note = key, title, note
        self.setFixedSize(164, 156)
        self.setAccessibleName(f"{title}. {note}")

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        p.drawImage(QRectF(40, 6, 84, 84), glass(self.key, "img", True, False))
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(8, 92, self.width() - 16, 20), Qt.AlignCenter, self.title)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(10, 114, self.width() - 20, 34), Qt.AlignHCenter | Qt.TextWordWrap,
                   self.note)


class Waiting(QWidget):
    """Пока картинки нет: QR-код и три шага, вопрос про телефон или «выключена»."""

    def __init__(self, parent, answer, power, guide):
        super().__init__(parent)
        self.mode = ""
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(14)
        column.addStretch()
        self.head = _Words(24, True, "fg")
        self.note = _Words(13, False, "mu")
        column.addWidget(self.head)
        self.plain = False                  # код ведёт прямо на компьютер, и телефон предупредит о сайте
        self.code = Code()
        self.code.setFixedSize(166, 166)
        column.addWidget(self.code, 0, Qt.AlignHCenter)
        column.addWidget(self.note)
        self.steps = QWidget()
        row = QHBoxLayout(self.steps)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addStretch()
        for key, title, note in (("cam_scan", "Наведи на код", "Телефон и компьютер в одной сети"),
                                 ("cam_tap", "Нажми «Начать»", "И разреши камеру с микрофоном"),
                                 ("cam_allow", "Разреши здесь", "Один раз для каждого телефона")):
            row.addWidget(Step(key, title, note))
        row.addStretch()
        column.addWidget(self.steps)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.no = pill("Отклонить", lambda: answer(False))
        self.yes = pill("Разрешить", lambda: answer(True), "go")
        self.on = pill("Включить", power, "go")
        self.help = pill("Телефон ругается на сайт?", guide)
        self.again = pill("Показать QR-код", lambda: self.reconnect(), "go")
        self.reconnect = lambda: None
        for item in (self.no, self.yes, self.on, self.again, self.help):
            buttons.addWidget(item)
        buttons.addStretch()
        column.addLayout(buttons)
        column.addStretch()

    def show_mode(self, mode, head, note=""):
        """mode: wait — ждём телефон, ask — он постучался, off — приём выключен."""
        self.mode = mode
        self.head.setText(head)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.code.setVisible(mode == "wait")
        self.no.setVisible(mode == "ask")
        self.yes.setVisible(mode == "ask")
        self.on.setVisible(mode == "off")
        self.again.setVisible(mode == "lost")
        self.help.setVisible(mode == "wait" and self.plain)
        self.fit_height()

    def fit_height(self):
        """В невысоком окне важнее код: этапы прячем."""
        self.steps.setVisible(self.mode == "wait" and self.height() >= 470)

    def resizeEvent(self, _):
        self.fit_height()


class _Words(QWidget):
    """Строка по центру: цвет берётся из темы при каждой отрисовке."""

    def __init__(self, size, bold, ink):
        super().__init__()
        self.size_, self.bold, self.ink, self.value = size, bold, ink, ""
        self.setFixedHeight(size + 14)

    def setText(self, value):
        self.value = value
        self.setAccessibleName(value)
        self.update()

    def text(self):
        return self.value

    def paintEvent(self, _):
        p = painter(self)
        face = font(self.size_, self.bold)
        if self.size_ >= 20:
            face.setFamilies([DISPLAY, *face.families()])
        p.setFont(face)
        p.setPen(QColor(T[self.ink]))
        words = QFontMetrics(face).elidedText(self.value, Qt.ElideRight, self.width())
        p.drawText(QRectF(self.rect()), Qt.AlignCenter, words)


class View(QWidget):
    """Карточка с картинкой телефона. Пока эфира нет, на ней лежит self.waiting."""

    def __init__(self, parent, answer, power, guide):
        super().__init__(parent)
        self.live, self.image, self.sound_only, self.level = False, None, False, 0.0
        self.chip, self.recording, self.grid, self.frame = "", "", False, 0
        self.battery = None
        self.waiting = Waiting(self, answer, power, guide)
        self.zoom = ZoomBar(self)
        self.stale, self.veil, self.soft = False, 0.0, None     # картинка пропала: насколько размыта и чем
        self.gone, self.stepped = False, 0.0                    # телефон ушёл совсем: предлагаем код заново
        self.back = pill("Показать QR-код", lambda: self.waiting.reconnect(), "go")
        self.back.setParent(self)
        self.back.hide()
        self.setAccessibleName("Картинка с телефона")

    def fade(self, stale, gone=False):
        """Плавно размыть кадр, когда телефон замолчал, и так же плавно вернуть."""
        now = time.monotonic()
        dt, self.stepped = min(.05, now - self.stepped) if now - self.stepped < .2 else .016, now
        self.stale, self.gone = stale, gone
        goal = float(stale)
        if self.veil == goal:
            return
        self.veil = goal if reduced_motion() or abs(goal - self.veil) < .01 else self.veil + (goal - self.veil) * min(1.0, dt * 7)
        self.back.setVisible(gone and self.veil > .6)
        self.update()

    def blurred(self):
        """Размытая копия последнего кадра: сжали в мелкую и растянули обратно."""
        if self.soft is None or self.soft[0] is not self.image:
            small = self.image
            for side in (240, 72, 28):
                small = small.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.soft = self.image, small.scaled(112, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self.soft[1]

    def silent(self, p, box):
        """Плашка «Камера не отвечает»: выплывает вместе с размытием."""
        t = self.veil * self.veil * (3 - 2 * self.veil)
        p.setOpacity(t)
        p.fillRect(box, QColor(12, 11, 10, 110))
        title, note = "Камера не отвечает", "Ждём подключения"
        wide = max(QFontMetrics(font(14)).horizontalAdvance(title), QFontMetrics(font(12, False)).horizontalAdvance(note)) + 88
        plate = QRectF(box.center().x() - wide / 2, box.center().y() - 32 + (1 - t) * 12, wide, 64)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(QColor(22, 20, 19, 178))
        p.drawRoundedRect(plate, 32, 32)
        beat = .5 if reduced_motion() else .5 + .5 * math.sin(time.monotonic() * 3.4)
        dot = QPointF(plate.left() + 33, plate.center().y())
        ink = QColor(T["ac"])
        ink.setAlpha(round(70 * (1 - beat)))
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawEllipse(dot, 7 + 7 * beat, 7 + 7 * beat)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(dot, 5, 5)
        p.setFont(font(14))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(plate.left() + 58, plate.top() + 13, wide - 70, 20), Qt.AlignVCenter, title)
        p.setFont(font(12, False))
        p.setPen(QColor(255, 255, 255, 170))
        p.drawText(QRectF(plate.left() + 58, plate.top() + 33, wide - 70, 18), Qt.AlignVCenter, note)
        p.setOpacity(1.0)

    def inner(self):
        return QRectF(self.rect()).adjusted(EDGE + 8, EDGE + 8, -EDGE - 8, -EDGE - 8)

    def place(self):
        self.waiting.setGeometry(self.rect().adjusted(EDGE, EDGE, -EDGE, -EDGE))
        box = self.inner()
        self.zoom.move(round(box.center().x() - self.zoom.width() / 2),
                       round(box.bottom() - self.zoom.height() - 14))
        self.back.adjustSize()
        self.back.move(round(box.center().x() - self.back.width() / 2), round(box.center().y() + 50))

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        card(p, QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE), 22)
        if not self.live:
            return
        box = self.inner()
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        p.save()
        p.setClipPath(shape)
        p.fillRect(box, QColor("#121110"))
        if self.image is not None and not self.sound_only:
            spot = fit(self.image, box)
            p.drawImage(spot, self.image)
            self.guides(p, spot)
        else:  # только микрофон: круг дышит по громкости
            p.setPen(Qt.NoPen)
            for k, alpha in ((2.1, 30), (1.5, 60), (1.0, 255)):
                colour = QColor(T["ac"])
                colour.setAlpha(alpha)
                p.setBrush(colour)
                radius = 36 * (1 + (k - 1) * min(1.0, self.level * 2.5))
                p.drawEllipse(box.center(), radius, radius)
        if self.veil > 0 and self.image is not None and not self.sound_only:
            p.setOpacity(self.veil)
            p.drawImage(fit(self.image, box), self.blurred())
            p.setOpacity(1.0)
            self.silent(p, box)
        p.restore()
        if self.chip:
            self.badge(p, box.left() + 14, box.top() + 14, self.chip, "ok")
        below_chip = 36 if self.chip else 0
        if self.battery:
            self.charge(p, box.left() + 14, box.top() + 14 + below_chip, *self.battery)
        if self.recording:
            words = f"Пишу на компьютер {self.recording}"
            wide = QFontMetrics(font(11)).horizontalAdvance(words) + 36
            below = below_chip + (36 if self.battery else 0) if wide + 30 + QFontMetrics(font(11)).horizontalAdvance(self.chip) + 36 \
                > box.width() else 0  # в узком окне метки не наезжают друг на друга
            self.badge(p, box.right() - wide - 14, box.top() + 14 + below, words, "ac")

    def guides(self, p, spot):
        ratio = FRAMES.get(self.frame)
        if ratio:
            wide = min(spot.width(), spot.height() * ratio)
            high = wide / ratio
            keep = QRectF(spot.center().x() - wide / 2, spot.center().y() - high / 2, wide, high)
            shade = QPainterPath()
            shade.addRect(spot)
            hole = QPainterPath()
            hole.addRect(keep)
            p.fillPath(shade.subtracted(hole), QColor(0, 0, 0, 120))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.5, Qt.DashLine))
            p.drawRect(keep)
            spot = keep
        if self.grid:
            p.setPen(QPen(QColor(255, 255, 255, 110), 1))
            for k in (1 / 3, 2 / 3):
                x, y = spot.left() + spot.width() * k, spot.top() + spot.height() * k
                p.drawLine(QPointF(x, spot.top()), QPointF(x, spot.bottom()))
                p.drawLine(QPointF(spot.left(), y), QPointF(spot.right(), y))

    def charge(self, p, x, y, level, charging):
        """Заряд телефона: батарейка и проценты; мало и не на зарядке — акцентом."""
        words = f"{level}%" + (" · заряжается" if charging else " · поставь на зарядку" if level <= 20 else "")
        p.setFont(font(11))
        box = QRectF(x, y, p.fontMetrics().horizontalAdvance(words) + 48, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(box, 14, 14)
        cell = QRectF(x + 11, y + 9, 19, 10)
        low = level <= 20 and not charging
        p.setBrush(QColor(T["ac"] if low else T["ok"]))
        p.drawRoundedRect(QRectF(cell.x() + 2, cell.y() + 2, max(2.0, (cell.width() - 4) * level / 100), 6), 1.5, 1.5)
        p.drawRoundedRect(QRectF(cell.right() + 1.5, cell.y() + 3, 2, 4), 1, 1)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#FFFFFF"), 1.3))
        p.drawRoundedRect(cell, 3, 3)
        p.drawText(box.adjusted(39, 0, -6, 0), Qt.AlignVCenter, words)

    def badge(self, p, x, y, words, dot):
        p.setFont(font(11))
        wide = p.fontMetrics().horizontalAdvance(words) + 36
        box = QRectF(x, y, wide, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(box, 14, 14)
        p.setBrush(QColor(T[dot]))
        p.drawEllipse(QPointF(x + 15, y + 14), 4, 4)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(box.adjusted(26, 0, -6, 0), Qt.AlignVCenter, words)
