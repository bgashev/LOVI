"""Нижняя панель «Созвона»: две персоны крупно, остальные голоса раскрываются под ними.

Подсветка одна на все десять голосов и плавно перетекает от выбранного к новому."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..typeface import DISPLAY
from ..widgets import T
from . import lens, voices

WIDE, PAD, PAIR_HIGH, MORE, ROW, ACT = 430, 10, 54, 34, 40, 54
PACE, SLOW, FAST, KNOB, MOOD_KNOB = 44, .5, 1.5, 58, 74


def mix(a, b, t):
    return QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t,
                  a.width() + (b.width() - a.width()) * t, a.height() + (b.height() - a.height()) * t)


class Dock(QWidget):
    picked = Signal(int)
    paced = Signal(float)  # скорость речи, 0.5–1.5
    felt = Signal(int)     # эмоциональность, номер из voices.MOODS
    moved = Signal()  # высота изменилась: пора переставить панель

    def __init__(self, parent, buttons):
        super().__init__(parent)
        self.buttons = buttons
        for item in buttons:
            item.setParent(self)
        self.current, self.listed, self.open, self.hover = 0, True, False, None
        self.share = 0.0            # насколько раскрыт список
        self.speed, self.dragging = 1.0, ""  # какой ползунок тянут
        self.mood = voices.MOOD
        self.start, self.t = None, 1.0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Выбор голоса")
        self.slide = self.motion(420, self.put_thumb)
        self.fold = self.motion(360, self.put_share)
        self.place()

    def motion(self, time, step):
        anim = QVariantAnimation(self)
        anim.setDuration(time)
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(step)
        return anim

    def put_thumb(self, value):
        self.t = value
        self.update()

    def put_share(self, value):
        self.share = value
        self.place()
        self.update()

    # --- состояние ---------------------------------------------------------------------
    def show_voice(self, number, listed=True, speed=1.0, mood=voices.MOOD):
        """Без анимации: созвон только открылся."""
        self.current, self.listed, self.start, self.t = number, listed, None, 1.0
        self.speed, self.dragging = min(FAST, max(SLOW, speed)), ""
        self.mood = min(len(voices.MOODS) - 1, max(0, mood))
        self.open = listed and number not in voices.PAIR
        self.share = float(self.open)
        self.dress()
        self.place()
        self.update()

    def dress(self):
        """Вторая кнопка без серой заливки: только тонкий контур."""
        c = QColor(T["fg"])
        self.buttons[0].setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid rgba({c.red()},{c.green()},"
            f"{c.blue()},40); border-radius: 21px; color: {T['fg']}; font-weight: 700; }}"
            f"QPushButton:hover {{ border: 1px solid {T['fg']}; }}")

    def choose(self, number):
        if number == self.current:
            return self.picked.emit(number)  # ещё раз: пусть представится
        self.start = self.thumb_rect()
        self.current = number
        self.slide.stop()
        self.t = 0.0
        self.slide.setStartValue(0.0)
        self.slide.setEndValue(1.0)
        self.slide.start()
        self.picked.emit(number)

    def set_speed(self, value):
        value = round(min(FAST, max(SLOW, value)) * 10) / 10
        if value != self.speed:
            self.speed = value
            self.paced.emit(value)
            self.update()

    def set_mood(self, number):
        number = min(len(voices.MOODS) - 1, max(0, number))
        if number != self.mood:
            self.mood = number
            self.felt.emit(number)
            self.update()

    def drag(self, x):
        speed = self.dragging == "speed"
        knob = KNOB if speed else MOOD_KNOB
        track = (self.track() if speed else self.mood_track()).adjusted(3 + knob / 2, 0,
                                                                        -3 - knob / 2, 0)
        share = (x - track.left()) / track.width()
        if speed:
            return self.set_speed(SLOW + share * (FAST - SLOW))
        self.set_mood(round(share * (len(voices.MOODS) - 1)))

    def slider_at(self, point):
        # «Эмоции» есть только у голосов с именами: там мы управляем тем, что они говорят
        if self.track().contains(point):
            return "speed"
        return "mood" if self.listed and self.mood_track().contains(point) else ""

    def toggle(self):
        self.open = not self.open
        self.fold.stop()
        self.fold.setStartValue(float(self.share))
        self.fold.setEndValue(float(self.open))
        self.fold.start()

    # --- геометрия ---------------------------------------------------------------------
    def plate_high(self):
        return PAIR_HIGH + 6 + MORE + round(self.share * (ROW * 2 + 6))

    def high(self):
        return PAD * 2 + ACT - 10 + PACE + (self.plate_high() + 10 + PACE if self.listed else 0)

    def place(self):
        parent = self.parentWidget()
        wide = min(WIDE, parent.width() - 24)
        self.setGeometry((parent.width() - wide) // 2, parent.height() - self.high() - 18,
                         wide, self.high())
        left = PAD
        half = (wide - PAD * 2 - 8) // 2
        for item in self.buttons:
            item.setGeometry(left, self.high() - PAD - 44, half, 44)
            left += half + 8
        self.moved.emit()

    def plate(self):
        return QRectF(PAD, PAD, self.width() - PAD * 2, self.plate_high())

    def mood_track(self):
        return self.track().translated(0, -PACE)

    def track(self):
        """Дорожка скорости: прямо над кнопками."""
        return QRectF(PAD + 78, self.height() - PAD - 44 - PACE, self.width() - PAD * 2 - 78, 34)

    def more(self):
        box = self.plate()
        return QRectF(box.left(), box.top() + PAIR_HIGH + 4, box.width(), MORE)

    def cells(self):
        """{номер голоса: прямоугольник} — только то, что сейчас можно нажать."""
        if not self.listed:
            return {}
        box = self.plate().adjusted(3, 3, -3, -3)
        half = box.width() / 2
        found = {number: QRectF(box.left() + i * half, box.top(), half, PAIR_HIGH - 6)
                 for i, number in enumerate(voices.PAIR)}
        if self.share > .5:
            top = self.more().bottom()
            wide = (box.width() - 68) / 4
            for line, (_, numbers) in enumerate(voices.GROUPS):
                for i, number in enumerate(numbers):
                    found[number] = QRectF(box.left() + 68 + i * wide, top + line * ROW + 2,
                                           wide, ROW - 4)
        return found

    def thumb_rect(self):
        cells = self.cells()
        goal = cells.get(self.current)
        if goal is None:  # выбранный спрятан в свёрнутом списке: подсветка ждёт у «Ещё голоса»
            goal = self.more().adjusted(4, 4, -4, -2)
        if self.start is None or self.t >= 1:
            return goal
        return mix(self.start, goal, self.t)

    # --- ввод --------------------------------------------------------------------------
    def under(self, point):
        for number, rect in self.cells().items():
            if rect.contains(point):
                return number
        return "more" if self.listed and self.more().contains(point) else None

    def mouseMoveEvent(self, event):
        if self.dragging:
            return self.drag(event.position().x())
        if self.slider_at(event.position()):
            self.hover = None
            self.setCursor(Qt.PointingHandCursor)
            return self.update()
        found = self.under(event.position())
        self.setCursor(Qt.PointingHandCursor if found is not None else Qt.ArrowCursor)
        if found != self.hover:
            self.hover = found
            self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        event.accept()  # нажатие по панели не должно перебивать ответ
        self.dragging = self.slider_at(event.position())
        if self.dragging:
            return self.drag(event.position().x())
        found = self.under(event.position())
        if found == "more":
            self.toggle()
        elif found is not None:
            self.choose(found)

    def mouseReleaseEvent(self, event):
        self.dragging = ""
        event.accept()

    def wheelEvent(self, event):
        slider = self.slider_at(event.position())
        if not slider:
            return event.ignore()
        step = 1 if event.angleDelta().y() > 0 else -1
        if slider == "speed":
            self.set_speed(self.speed + step / 10)
        else:
            self.set_mood(self.mood + step)
        event.accept()

    def keyPressEvent(self, event):
        pace = {Qt.Key_Down: -.1, Qt.Key_Up: .1}.get(event.key())
        if pace:
            return self.set_speed(self.speed + pace)
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step or not self.listed:
            return super().keyPressEvent(event)
        order = sorted(self.cells(), key=lambda n: (self.cells()[n].top(), self.cells()[n].left()))
        at = order.index(self.current) if self.current in order else 0
        self.choose(order[(at + step) % len(order)])

    # --- рисование ---------------------------------------------------------------------
    def paint_slider(self, p, title, track, share, knob_wide, text):
        """Тонкая линия и чернильная капсула на ней."""
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(PAD + 8, track.top(), 70, track.height()), Qt.AlignVCenter, title)
        room = track.width() - 6 - knob_wide
        left, mid = track.left() + 3 + knob_wide / 2, track.center().y()
        rail = QColor(T["fg"])
        rail.setAlphaF(.14)
        p.setPen(QPen(rail, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(left, mid), QPointF(left + room, mid))
        if share > 0:
            p.setPen(QPen(QColor(T["fg"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(left, mid), QPointF(left + room * share, mid))
        knob = QRectF(left - knob_wide / 2 + room * share, track.top() + 3, knob_wide,
                      track.height() - 6)
        self.ink(p, knob, knob.height() / 2)
        p.setFont(font(12, True))
        p.setPen(QColor(T["bg"]))
        p.drawText(knob, Qt.AlignCenter, text)

    def ink(self, p, rect, radius):
        """Чернильная плашка с мягкой тенью."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(29, 27, 24, 34))
        p.drawRoundedRect(rect.translated(0, 3), radius, radius)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(rect, radius, radius)

    def paint_sliders(self, p):
        self.paint_slider(p, "Скорость", self.track(), (self.speed - SLOW) / (FAST - SLOW),
                          KNOB, f"{self.speed:.1f}×".replace(".", ","))
        if self.listed:
            self.paint_slider(p, "Эмоции", self.mood_track(),
                              self.mood / (len(voices.MOODS) - 1), MOOD_KNOB,
                              voices.MOODS[self.mood][0])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        lens.slab(p, self.rect(), 22)
        self.paint_sliders(p)
        if not self.listed:
            return p.end()
        white = QColor("#FFFFFF") if not lens.dark() else QColor(T["card"])
        plate = self.plate()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(white)
        p.drawRoundedRect(plate, 16, 16)
        spot = self.thumb_rect()
        self.ink(p, spot, 12)
        cells = self.cells()
        for number, rect in cells.items():
            under = spot.contains(rect.center())  # подпись светлеет, когда плашка под ней
            lit = under or number == self.hover
            p.setPen(QColor(T["bg" if under else "fg" if lit else "mu"]))
            if number in voices.PAIR:
                title = font(12, True)
                title.setFamily(DISPLAY)
                p.setFont(title)
                p.drawText(rect.adjusted(0, 6, 0, -20), Qt.AlignCenter, voices.name(number))
                p.setFont(font(11, False))
                note = QColor(T["bg" if under else "mu"])
                note.setAlphaF(.7 if under else 1.0)
                p.setPen(note)
                p.drawText(rect.adjusted(0, 24, 0, -3), Qt.AlignCenter,
                           "женский" if voices.female(number) else "мужской")
        more = self.more()
        p.setFont(font(12, True))
        hidden = self.current not in voices.PAIR and self.share <= .5
        parked = spot.contains(more.center())
        p.setPen(QColor(T["bg" if parked else "fg" if self.hover == "more" else "mu"]))
        p.drawText(more.adjusted(14, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   f"Сейчас: {voices.name(self.current)}" if hidden else "Ещё 8 голосов")
        tip = QPointF(more.right() - 20, more.center().y())
        way = 1 - 2 * self.share
        p.setPen(QPen(QColor(T["bg" if parked else "mu"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([tip + QPointF(-4, -2 * way), tip + QPointF(0, 2 * way),
                        tip + QPointF(4, -2 * way)])
        if self.share > .02:
            p.save()
            p.setClipRect(plate)
            p.setOpacity(self.share)
            for line, (title, numbers) in enumerate(voices.GROUPS):
                top = more.bottom() + line * ROW + 2
                p.setFont(font(12, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(plate.left() + 17, top, 60, ROW - 4), Qt.AlignVCenter, title)
                wide = (plate.width() - 6 - 68) / 4
                for i, number in enumerate(numbers):
                    p.setFont(font(13, True))
                    box = QRectF(plate.left() + 3 + 68 + i * wide, top, wide, ROW - 4)
                    p.setPen(QColor(T["bg" if spot.contains(box.center())
                                      else "fg" if number == self.hover else "mu"]))
                    p.drawText(box, Qt.AlignCenter, voices.name(number))
            p.restore()
        p.end()
