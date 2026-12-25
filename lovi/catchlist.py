"""Список «Улова»: плашки с обложками одним полотном. Строки сами доезжают на новые места, тают
и проступают, прокрутка скользит, края списка растворяются в панели."""
import math
import os
import time

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDrag, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

from . import pace
from . import voiceparts
from .parts import font
from .toolparts import heading, painter
from .widgets import T, reduced_motion

ROW, RUN, DAY, GAP = 66, 84, 32, 6
COVER = (86, 50)
MELT = 34
KEY = 32          # сторона кнопки в капсуле действий


def toward(value, goal, passed, speed=14):
    return goal + (value - goal) * math.exp(-passed * speed)


def tint(name, alpha):
    colour = QColor(T[name])
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


class Slot:
    """Строка или заголовок дня: где стоит сейчас и куда едет."""

    def __init__(self, key, high):
        self.key, self.high = key, high
        self.y = self.goal = 0.0
        self.here, self.want = 0.0, 1.0       # проступила / должна быть
        self.lit = 0.0                        # подсветка под курсором
        self.done = None                      # нарисованная доля загрузки
        self.wave = 0.0                       # блик «поймано»
        self.wait = 0.0                       # очередь появления


class Catch(QWidget):
    opened = Signal(object)
    asked = Signal(str, object)               # действие и загрузка
    missed = Signal()                         # тянут файл, которого уже нет
    menu = Signal(object, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.slots, self.order = {}, []       # ключ → Slot; порядок сверху вниз
        self.names = {}                       # заголовки дней
        self.scroll = self.target = 0.0
        self.full = 0.0
        self.hover, self.key, self.press, self.drag_bar = None, None, None, None
        self.picked = None                    # строка, выбранная с клавиатуры
        self.bar = 0.0
        self.dragging = False
        self.empty = ("", "")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Список загрузок")
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.tick)
        self.stamp = 0.0

    # --- состав ---------------------------------------------------------------
    def set(self, groups, fresh=False):
        """groups: [(ключ, заголовок, [загрузки])]. fresh — список открыли заново, без переездов."""
        wanted, y = [], 0.0
        self.names = {}
        for key, title, tasks in groups:
            self.names[key] = (title, len(tasks))
            wanted.append((key, DAY, y))
            y += DAY
            for task in tasks:
                high = RUN if task.status == "run" else ROW
                wanted.append((task, high, y))
                y += high + GAP
            y += 8
        self.full = max(0.0, y - 8)
        keep = {key for key, _, _ in wanted}
        for key, slot in list(self.slots.items()):
            if key not in keep:
                slot.want = 0.0
                if fresh:
                    del self.slots[key]
        late = 0
        for key, high, goal in wanted:
            slot = self.slots.get(key)
            if slot is None:
                slot = self.slots[key] = Slot(key, high)
                slot.y = goal + 14
                slot.wait = min(late, 8) * .022
                late += 1
            elif slot.want == 0.0:
                slot.y = goal
            slot.goal, slot.want = goal, 1.0
            slot.high = high
        self.order = [key for key, _, _ in wanted]
        if fresh or reduced_motion():
            self.scroll = self.target = 0.0 if fresh else self.target
            self.settle()
        self.target = self.clamp(self.target)
        self.wake()

    def settle(self):
        for key, slot in list(self.slots.items()):
            if slot.want == 0.0:
                del self.slots[key]
                continue
            slot.y, slot.here, slot.wait = slot.goal, 1.0, 0.0
            if not isinstance(key, str) and key.status == "run":
                slot.done = key.progress

    def catch(self, task):
        """Только что докачали: по плашке пробегает блик."""
        slot = self.slots.get(task)
        if slot and not reduced_motion():
            slot.wave = 1.0
            self.wake()

    def tasks(self):
        return [key for key in self.order if not isinstance(key, str)]

    # --- движение ---------------------------------------------------------------
    def clamp(self, value):
        return max(0.0, min(value, max(0.0, self.full + 10 - self.height())))

    def wake(self):
        if not self.clock.isActive():
            self.stamp = time.monotonic()
            self.clock.start()
        self.update()

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        busy = False
        self.target = self.clamp(self.target)
        if abs(self.scroll - self.target) > .3:
            self.scroll, busy = toward(self.scroll, self.target, passed, 16), True
        else:
            self.scroll = self.target
        for key, slot in list(self.slots.items()):
            if slot.wait > 0:
                slot.wait -= passed
                busy = True
                continue
            if abs(slot.y - slot.goal) > .3:
                slot.y, busy = toward(slot.y, slot.goal, passed, 13), True
            else:
                slot.y = slot.goal
            if abs(slot.here - slot.want) > .01:
                slot.here, busy = toward(slot.here, slot.want, passed, 16 if slot.want else 20), True
            else:
                slot.here = slot.want
                if not slot.want:
                    del self.slots[key]
                    continue
            lit = 1.0 if key is self.hover or (key is self.picked and self.hasFocus()) else 0.0
            if abs(slot.lit - lit) > .01:
                slot.lit, busy = toward(slot.lit, lit, passed, 17), True
            else:
                slot.lit = lit
            if slot.wave > 0:
                slot.wave, busy = max(0.0, slot.wave - passed / .9), True
            if not isinstance(key, str) and key.status == "run":
                if slot.done is None:
                    slot.done = 0.0
                if abs(slot.done - key.progress) > .0005:
                    slot.done, busy = toward(slot.done, max(0.0, min(1.0, key.progress)), passed, 4), True
        bar = 1.0 if self.drag_bar is not None or abs(self.scroll - self.target) > 1 else 0.0
        if abs(self.bar - bar) > .01:
            self.bar, busy = toward(self.bar, bar, passed, 14 if bar else 2.5), True
        self.update()
        if not busy:
            self.clock.stop()

    def resizeEvent(self, _):
        self.scroll = self.target = self.clamp(self.target)

    def hideEvent(self, _):
        self.clock.stop()
        self.hover = self.key = None

    # --- геометрия ---------------------------------------------------------------
    def box(self, slot):
        return QRectF(2, slot.y - self.scroll, self.width() - 14, slot.high)

    def cover_box(self, slot):
        box = self.box(slot)
        return QRectF(box.left() + 8, box.top() + 8, *COVER)

    def keys(self, task):
        """Что можно сделать с загрузкой: (действие, значок, подсказка)."""
        from .feed import there
        if task.status == "run":
            return [("cancel", "close", "Отменить загрузку")]
        first = [("open", "play" if self.playable(task) else "open", "Открыть"), ("folder", "folder", "Показать в папке"),
                 ("phone", "phone", "Передать на телефон")] if task.status == "done" and there(task) \
            else [("again", "retry", "Скачать ещё раз")]
        return first + [("forget", "close", "Убрать из списка, файл останется")]

    @staticmethod
    def playable(task):
        from .feed import kind_of
        return kind_of(task) in ("video", "audio")

    def tray(self, slot):
        """Капсула действий справа: (прямоугольник, [(действие, значок, подсказка, место)])."""
        keys, box = self.keys(slot.key), self.box(slot)
        wide = KEY * len(keys) + 6
        rect = QRectF(box.right() - wide - 10, box.top() + (slot.high - KEY - 6) / 2, wide, KEY + 6)
        return rect, [(*item, QRectF(rect.left() + 3 + i * KEY, rect.top() + 3, KEY, KEY)) for i, item in enumerate(keys)]

    def at(self, point):
        """(загрузка, действие, подсказка) под курсором."""
        for key in self.order:
            slot = self.slots.get(key)
            if slot is None or isinstance(key, str) or not self.box(slot).contains(point):
                continue
            for action, _, tip, spot in self.tray(slot)[1]:
                if spot.contains(point):
                    return key, action, tip
            return key, None, ""
        return None, None, ""

    def rail(self):
        """Бегунок прокрутки или None, если всё помещается."""
        room = self.full + 10
        if room <= self.height() + 1:
            return None
        high = max(36.0, self.height() * self.height() / room)
        share = self.scroll / (room - self.height())
        return QRectF(self.width() - 7, 4 + share * (self.height() - high - 8), 4, high)

    # --- мышь ---------------------------------------------------------------
    def look(self, point):
        task, action, tip = self.at(point)
        if (task, action) != (self.hover, self.key):
            changed = action != self.key or task is not self.hover
            self.hover, self.key = task, action
            if changed:
                QToolTip.hideText()
            self.wake()
        ready = task is not None and (action or task.status == "run" or self.can_drag(task))
        self.setCursor(Qt.PointingHandCursor if ready else Qt.ArrowCursor)

    @staticmethod
    def can_drag(task):
        from .feed import there
        return task.status == "done" and there(task)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            task, action, tip = self.at(QPointF(event.pos()))
            text = tip or (task.title if task is not None else "")
            QToolTip.showText(event.globalPos(), text, self) if text else QToolTip.hideText()
            return True
        return super().event(event)

    def mouseMoveEvent(self, event):
        spot = event.position()
        if self.drag_bar is not None:
            rail = self.rail()
            if rail is not None:
                room = self.full + 10 - self.height()
                self.target = self.scroll = self.clamp(self.drag_bar[1] + (spot.y() - self.drag_bar[0]) * room /
                                                       max(1.0, self.height() - rail.height() - 8))
                self.wake()
            return
        if self.press is not None and event.buttons() & Qt.LeftButton:
            task, start, action = self.press
            if not action and self.can_drag(task) and \
                    (spot - start).manhattanLength() > QApplication.startDragDistance():
                self.press = None
                self.carry(task)
            return
        self.look(spot)

    def mousePressEvent(self, event):
        spot = event.position()
        rail = self.rail()
        if event.button() != Qt.LeftButton:
            return
        if rail is not None and spot.x() > self.width() - 12:
            if not rail.adjusted(-8, 0, 8, 0).contains(spot):
                self.target = self.clamp((spot.y() / self.height()) * (self.full + 10) - self.height() / 2)
                self.scroll = self.target
            self.drag_bar = (spot.y(), self.scroll)
            return self.wake()
        task, action, _ = self.at(spot)
        self.picked = task or self.picked
        self.press = (task, spot, action) if task is not None else None
        self.update()

    def mouseReleaseEvent(self, event):
        if self.drag_bar is not None:
            self.drag_bar = None
            return self.wake()
        pressed, self.press = self.press, None
        if pressed is None or event.button() != Qt.LeftButton:
            return
        task, action, _ = self.at(event.position())
        if task is not pressed[0] or action != pressed[2]:
            return
        if action:
            self.asked.emit(action, task)
        elif task.status == "run":
            self.opened.emit(task)

    def mouseDoubleClickEvent(self, event):
        task, action, _ = self.at(event.position())
        if task is not None and not action and self.can_drag(task):
            self.asked.emit("open", task)

    def leaveEvent(self, _):
        self.hover = self.key = None
        self.wake()

    def wheelEvent(self, event):
        exact = event.pixelDelta().y()
        if exact:                                   # трекпад: палец ведёт сам, доводить нечего
            self.target = self.scroll = self.clamp(self.scroll - exact)
        else:
            self.target = self.clamp(self.target - event.angleDelta().y() * .9)
        self.look(event.position())
        self.wake()
        event.accept()

    def contextMenuEvent(self, event):
        task = self.at(QPointF(event.pos()))[0] if event.reason() == event.Reason.Mouse else self.picked
        if task is not None:
            self.menu.emit(task, event.globalPos())

    def carry(self, task):
        """Готовый файл тащат в проводник или в другую программу."""
        from .feed import draw_cover
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(f) for f in task.files if os.path.exists(f)])
        if not data.urls():
            return self.missed.emit()
        drag = QDrag(self)
        drag.setMimeData(data)
        pix = QPixmap(*COVER)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        draw_cover(p, QRectF(0, 0, *COVER), task)
        p.end()
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(COVER[0] // 2, COVER[1] // 2))
        self.dragging = True
        drag.exec(Qt.CopyAction)                    # только копия: проводник не должен уносить файл
        self.dragging = False

    # --- клавиши ---------------------------------------------------------------
    def focusInEvent(self, _):
        self.wake()

    def focusOutEvent(self, _):
        self.wake()

    def keyPressEvent(self, event):
        tasks, key = self.tasks(), event.key()
        if key in (Qt.Key_Down, Qt.Key_Up) and tasks:
            step = 1 if key == Qt.Key_Down else -1
            at = tasks.index(self.picked) + step if self.picked in tasks else 0
            self.picked = tasks[max(0, min(len(tasks) - 1, at))]
            slot = self.slots[self.picked]
            if slot.goal - MELT < self.target:
                self.target = self.clamp(slot.goal - MELT)
            elif slot.goal + slot.high + MELT > self.target + self.height():
                self.target = self.clamp(slot.goal + slot.high + MELT - self.height())
            self.setAccessibleDescription(self.picked.title)
            self.wake()
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self.picked in tasks:
            if self.picked.status == "run":
                self.opened.emit(self.picked)
            else:
                self.asked.emit(self.keys(self.picked)[0][0], self.picked)
        elif key == Qt.Key_Delete and self.picked in tasks:
            gone, at = self.picked, tasks.index(self.picked)
            rest = [t for t in tasks if t is not gone]
            self.picked = rest[min(at, len(rest) - 1)] if rest else None
            self.asked.emit("cancel" if gone.status == "run" else "forget", gone)
        elif key in (Qt.Key_PageDown, Qt.Key_PageUp, Qt.Key_Home, Qt.Key_End):
            page = self.height() * .8
            self.target = self.clamp({Qt.Key_PageDown: self.target + page, Qt.Key_PageUp: self.target - page,
                                      Qt.Key_Home: 0.0, Qt.Key_End: self.full}[key])
            self.wake()
        else:
            super().keyPressEvent(event)

    # --- вид ---------------------------------------------------------------
    def pieces(self, dx, dy):
        """Снимки видимых строк для «перелива» панели: [(x, y, картинка)]."""
        ratio, out = self.devicePixelRatioF(), []
        for key in self.order:
            slot = self.slots.get(key)
            if slot is None:
                continue
            top, high = slot.y - self.scroll, slot.high + (0 if isinstance(key, str) else 2)
            if top + high <= 0 or top >= self.height():
                continue
            cut = min(high, self.height() - top)
            pix = QPixmap(round(self.width() * ratio), round(cut * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
            p.translate(0, -top)
            here, slot.here = slot.here, 1.0
            self.paint_slot(p, slot)
            slot.here = here
            if top + high > self.height() - MELT:
                p.translate(0, top)
                self.melt(p, self.height() - top, -1)
            p.end()
            out.append((dx, dy + top, pix))
        return out

    def melt(self, p, edge, way):
        """Край растворяется: стираем уже нарисованное, а не закрашиваем цветом панели."""
        fade = QLinearGradient(0, edge, 0, edge + way * MELT)
        for k in range(6):
            x = k / 5
            fade.setColorAt(x, QColor(0, 0, 0, round(255 * x * x * (3 - 2 * x))))
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(QRectF(0, edge if way > 0 else edge - MELT, self.width(), MELT), fade)
        p.restore()

    def paintEvent(self, _):
        ratio = self.devicePixelRatioF()
        size = self.size() * ratio
        if getattr(self, "sheet", None) is None or self.sheet.size() != size:
            self.sheet = QPixmap(size)
            self.sheet.setDevicePixelRatio(ratio)
        self.sheet.fill(Qt.transparent)
        p = QPainter(self.sheet)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        shown = 0
        for slot in sorted(self.slots.values(), key=lambda s: s.want):   # уходящие снизу
            if slot.wait <= 0 and slot.y - self.scroll < self.height() and slot.y + slot.high > self.scroll:
                self.paint_slot(p, slot)
                shown += slot.want
        if self.scroll > 1:
            self.melt(p, 0, 1)
        if self.target < self.clamp(1e9) - 1 or self.scroll < self.clamp(1e9) - 1:
            self.melt(p, self.height(), -1)
        p.end()
        p = painter(self)
        p.drawPixmap(0, 0, self.sheet)
        if not self.order:
            self.paint_empty(p)
        rail = self.rail()
        if rail is not None:
            near = .22 + .3 * self.bar
            p.setPen(Qt.NoPen)
            p.setBrush(tint("fg", near))
            p.drawRoundedRect(rail, 2, 2)

    def paint_empty(self, p):
        from .taskdock import art
        middle = QPointF(self.width() / 2, self.height() * .42)
        p.drawImage(QRectF(middle.x() - 39, middle.y() - 70, 78, 78), art("loader"))
        title, note = self.empty
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QRectF(0, middle.y() + 18, self.width(), 24), Qt.AlignCenter, title)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(0, middle.y() + 44, self.width(), 20), Qt.AlignCenter, note)

    def paint_slot(self, p, slot):
        p.save()
        p.setOpacity(p.opacity() * max(0.0, min(1.0, slot.here)))
        if isinstance(slot.key, str):
            title, count = self.names.get(slot.key, ("", 0))
            top = slot.y - self.scroll
            p.setFont(font(12))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(10, top, 200, DAY - 4), Qt.AlignLeft | Qt.AlignVCenter, title)
            if count:
                left = 18 + p.fontMetrics().horizontalAdvance(title)
                p.setFont(font(12, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(left, top, 60, DAY - 4), Qt.AlignLeft | Qt.AlignVCenter, str(count))
        else:
            if not slot.want:                       # уходит: чуть сжимается к своему центру
                c, k = self.box(slot).center(), .94 + .06 * slot.here
                p.translate(c)
                p.scale(k, k)
                p.translate(-c)
            self.paint_row(p, slot)
        p.restore()

    def paint_row(self, p, slot):
        from .feed import draw_cover, there
        task, box = slot.key, self.box(slot)
        run = task.status == "run"
        shape = QPainterPath()
        shape.addRoundedRect(box, 20, 20)
        p.fillPath(shape, voiceparts.fill())
        if slot.lit:
            p.fillPath(shape, tint("fg", .055 * slot.lit))
        if run:
            self.paint_run(p, slot, box, shape)
        # обложка: под курсором чуть приближается
        cover = self.cover_box(slot)
        pane = QPainterPath()
        pane.addRoundedRect(cover, 13, 13)
        p.save()
        p.setClipPath(pane, Qt.IntersectClip)
        grow = 3.5 * slot.lit
        draw_cover(p, cover.adjusted(-grow, -grow * .6, grow, grow * .6), task)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(pane)
        # подписи уступают место капсуле действий
        rect, keys = self.tray(slot)
        if run:                                      # процент крупно, рядом с крестиком
            p.setPen(QColor(T["fg"]))
            p.setFont(heading(17))
            share = f"{round((slot.done or 0) * 100)}%"
            p.drawText(QRectF(rect.left() - 74, rect.top(), 64, rect.height()), Qt.AlignRight | Qt.AlignVCenter, share)
        left = cover.right() + 14
        right = box.right() - 16 - (rect.width() * slot.lit if not run else rect.width() + 74)
        middle = cover.center().y()
        lost = task.status == "done" and not there(task)
        p.setPen(tint("fg", .55 if lost else 1.0))
        p.setFont(font(13))
        name = names(task)
        p.drawText(QRectF(left, middle - 22, right - left, 21), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.ElideRight, int(right - left)))
        x = left
        tag = stamp(task)
        if tag:                                      # формат: маленькая метка вместо слов «Звук MP3»
            p.setFont(font(9))
            wide = p.fontMetrics().horizontalAdvance(tag) + 12
            badge = QRectF(x, middle + 3, wide, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(tint("fg", .10))
            p.drawRoundedRect(badge, 6, 6)
            p.setPen(tint("fg", .78))
            p.drawText(badge, Qt.AlignCenter, tag)
            x += wide + 8
        p.setFont(font(11, False))
        p.setPen(QColor(T["bad"] if lost or task.status == "error" else T["mu"]))
        p.drawText(QRectF(x, middle + 1, right - x, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line(task), Qt.ElideRight, int(right - x)))
        if slot.lit > .02 or run:
            self.paint_tray(p, slot, rect, keys, 1.0 if run else slot.lit)
        if slot.wave > 0:                            # блик «поймано»
            at = box.left() + box.width() * (1 - slot.wave) * 1.5 - 90
            shine = QLinearGradient(at, 0, at + 160, 0)
            shine.setColorAt(0, tint("ac", 0))
            shine.setColorAt(.5, tint("ac", .42 * min(1.0, slot.wave * 2)))
            shine.setColorAt(1, tint("ac", 0))
            p.fillPath(shape, shine)
        if slot.key is self.picked and self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tint("ac", .6), 1.5))
            p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), 19, 19)

    def paint_run(self, p, slot, box, shape):
        """Ход заливает саму плашку, а скорость бежит в ней тихой волной."""
        task = slot.key
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        edge = box.width() * max(.012, slot.done or 0.0)
        glow = QLinearGradient(box.left(), 0, box.left() + edge, 0)
        glow.setColorAt(0, tint("ac", .10))
        glow.setColorAt(1, tint("ac", .26))
        p.fillRect(QRectF(box.left(), box.top(), edge, box.height()), glow)
        speeds = list(task.speeds)
        if len(speeds) > 2 and max(speeds) > 0:
            top, step = max(speeds), box.width() / (task.speeds.maxlen - 1)
            points = [QPointF(box.right() - (len(speeds) - 1 - i) * step, box.bottom() - 3 - 20 * v / top)
                      for i, v in enumerate(speeds)]
            wave = QPainterPath(points[0])
            for a, b in zip(points, points[1:]):
                mid = (a.x() + b.x()) / 2
                wave.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
            wave.lineTo(points[-1].x(), box.bottom())
            wave.lineTo(points[0].x(), box.bottom())
            wave.closeSubpath()
            p.fillPath(wave, tint("ac", .14))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(box.left() - 4, box.bottom() - 3, edge + 4, 6), 3, 3)
        p.restore()

    def paint_tray(self, p, slot, rect, keys, k):
        from .llm import lens
        p.save()
        p.setOpacity(p.opacity() * k)
        p.translate(16 * (1 - k), 0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        for i, (action, icon, _, spot) in enumerate(keys):
            hot = slot.key is self.hover and action == self.key
            main = i == 0 and len(keys) > 1
            if main:
                p.setBrush(QColor(T["ac2" if hot else "ac"]))
                p.drawEllipse(spot.adjusted(1, 1, -1, -1))
            elif hot:
                p.setBrush(tint("fg", .12))
                p.drawEllipse(spot.adjusted(1, 1, -1, -1))
            lens.draw(p, icon, spot.center(), 17, QColor(T["on"]) if main else tint("fg", 1.0 if hot else .72))
            p.setPen(Qt.NoPen)
        p.restore()


_names = {}


def names(task):
    """Название без «Official Video» и номера ролика."""
    from . import songname
    if task.title not in _names:
        if len(_names) > 500:
            _names.clear()
        _names[task.title] = songname.tidy(task.title)
    return _names[task.title]


def stamp(task):
    """Формат файла короткой меткой: MP3, MP4, JPG."""
    if task.files and task.status != "run":
        ext = os.path.splitext(task.files[0])[1].lstrip(".").upper()
        if 1 < len(ext) <= 5:
            return ext
    return ""


def line(task):
    """Вторая строка: источник, вес или ход дела."""
    from . import engine
    from .feed import remaining, status_text
    site = engine.platform_of(task.url)
    many = f"{len(task.files)} шт." if task.status == "done" and len(task.files) > 1 else ""
    what = task.label if task.status == "run" or not stamp(task) else ""
    speed = f"{task.speed / 1048576:.1f} МБ/с".replace(".", ",") if task.status == "run" and task.speed else ""
    if task.status == "run":
        wait = "осталось " + remaining(task.eta) if task.eta is not None else task.detail or "Ищу файл…"
        return " · ".join(x for x in (site, what, speed, wait) if x)
    return " · ".join(x for x in (site, what, many, status_text(task)) if x)
