"""«Световой стол»: страницы будущего PDF плитками, их вес и сжатие перед сборкой."""
import math
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import pace
from . import pdfmaker
from .parts import font
from .showcase import GlassSegmented
from .widgets import T, button

CELL_W, CELL_H = 136, 134
HEAVY = 10 * 1048576  # тяжелее этого предлагаем сжать фото
MAIL = 5 * 1048576
MODES = (("orig", "Оригинал"), ("screen", "Для экрана"), ("mail", "Для почты"))


class Weigher(QObject):
    """Считает в стороне, сколько каждое фото займёт в PDF; ответы запоминаются."""
    ready = Signal(int, str, int)

    def __init__(self):
        super().__init__()
        self.known, self.queue, self.busy, self.closed = {}, [], False, False
        self.lock = threading.Lock()

    def get(self, item, mode):
        """Байты или None, пока считаем."""
        key = (item.id, mode)
        if key in self.known:
            return self.known[key]
        with self.lock:
            if (item.id, item.path, mode) not in self.queue:
                self.queue.append((item.id, item.path, mode))
            if self.busy:
                return None
            self.busy = True
        threading.Thread(target=self.work, daemon=True).start()
        return None

    def work(self):
        while True:
            with self.lock:
                if not self.queue or self.closed:
                    self.busy = False
                    return
                number, path, mode = self.queue[0]
            try:
                size = pdfmaker.estimate(path, mode)
            except Exception:  # нечитаемый файл в PDF не попадёт
                size = 0
            self.known[(number, mode)] = size
            with self.lock:
                if self.queue and self.queue[0] == (number, path, mode):
                    self.queue.pop(0)
            try:
                self.ready.emit(number, mode, size)
            except RuntimeError:  # окно уже закрыто
                return

    def close(self):
        self.closed = True


class Weigh(QWidget):
    """Вес будущего PDF, три режима подготовки фото и подсказка."""
    changed = Signal(str)
    HIGH = 128

    def __init__(self, parent):
        super().__init__(parent)
        self.choice = GlassSegmented(MODES, "orig", 80, 28, True)
        self.choice.setParent(self)
        self.choice.changed.connect(self.changed.emit)
        self.tip = button("", "", self.lighten)
        self.tip.setParent(self)
        self.count, self.size, self.whole = 0, None, None

    def mode(self):
        return self.choice.key()

    def reset(self):
        if self.mode() != "orig":
            self.choice.select("orig")

    def lighten(self):
        if self.mode() == "orig" and (self.whole or 0) > HEAVY:
            self.choice.select("screen")

    def number(self):
        if self.size is None:
            return "…"
        if self.size < 1048576 * .95:
            return f"{max(round(self.size / 1024), 1)}"
        return f"{self.size / 1048576:.1f}".replace(".", ",")

    def unit(self):
        return "КБ" if self.size is not None and self.size < 1048576 * .95 else "МБ"

    def show_total(self, count, size, whole):
        self.count, self.size, self.whole = count, size, whole
        offer = False
        if size is None:
            text, tone = "Прикидываю вес…", "mu"
        elif self.mode() == "orig" and size > HEAVY:
            text, tone, offer = "Тяжеловато. Сжать фото перед сборкой →", "ac", True
        elif self.mode() == "mail" and size > MAIL:
            text, tone = "Для почты всё ещё больше 5 МБ", "ac"
        elif self.mode() != "orig":
            text, tone = "Сожму копии, оригиналы не трону", "ok"
        else:
            text, tone = "Нормальный вес, качество исходное", "ok"
        shade = QColor(T[tone])
        self.tip.setText(text)
        self.tip.setEnabled(True)
        self.tip.setCursor(Qt.PointingHandCursor if offer else Qt.ArrowCursor)
        self.tip.setStyleSheet(
            f"QPushButton {{ background: rgba({shade.red()},{shade.green()},{shade.blue()},34);"
            f" color: {T[tone]}; border: none; border-radius: 13px; font-size: 11px;"
            f" font-weight: 700; padding: 0 4px; }}")
        self.setAccessibleName(f"Вес PDF примерно {self.number()} {self.unit()}")
        self.update()

    def resizeEvent(self, _):
        wide = (self.width() - 16) // 3
        self.choice.cell = wide
        self.choice.setFixedSize(wide * 3, 28)
        for item in self.choice.buttons:
            item.setFixedSize(wide, 28)
            item.setStyleSheet("QPushButton, QPushButton:hover, QPushButton:pressed "
                               "{ background: transparent; padding: 0; font-size: 11px; }")
        self.choice.move(8, 50)
        self.tip.setGeometry(8, 86, self.width() - 16, max(min(self.height() - 94, 34), 0))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        big = font(28)
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        text = "≈ " + self.number()
        p.drawText(QRectF(14, 6, self.width() - 28, 40), Qt.AlignLeft | Qt.AlignVCenter, text)
        left = 14 + p.fontMetrics().horizontalAdvance(text) + 6
        p.setFont(font(12))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(left, 12, 40, 34), Qt.AlignLeft | Qt.AlignVCenter, self.unit())
        p.drawText(QRectF(14, 6, self.width() - 28, 40), Qt.AlignRight | Qt.AlignVCenter,
                   f"{self.count} фото")


class Table(QWidget):
    """Плитки страниц: тянуть, поворачивать, убирать. Порядок общий со списком конвертера."""
    changed = Signal()
    more = Signal()

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.scroll, self.over, self.current = 0.0, -1, -1
        self.press, self.drag, self.point, self.grab = None, None, QPointF(), QPointF()
        self.locked, self.entered = False, 0.0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Страницы будущего PDF")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    # --- состав и места ---
    def pages(self):
        return [i for i in self.owner.list.items if i.kind == "img"]

    def columns(self):
        return max(self.width() // CELL_W, 1)

    def goal(self, index):
        columns = self.columns()
        wide = self.width() / columns
        return QPointF((index % columns + .5) * wide, index // columns * CELL_H + CELL_H / 2)

    def room(self):
        rows = math.ceil((len(self.pages()) + 1) / self.columns())
        return max(rows * CELL_H - self.height(), 0)

    def scroll_to(self, value):
        self.scroll = min(max(value, 0.0), float(self.room()))
        self.update()

    def wake(self):
        self.scroll_to(self.scroll)
        if not self.timer.isActive():
            pace.steady(self.timer).start()
        self.update()

    def enter(self):
        """Плитки слетаются на стол слева, оттуда, где был список."""
        now = time.monotonic()
        for index, item in enumerate(self.pages()):
            item.tx, item.ty = CELL_W * .4, 30 + min(index, 8) * 60
            item.born = now + min(index, 14) * .035
        self.scroll, self.current, self.entered = 0.0, -1, now
        self.wake()

    def reset(self):
        self.scroll, self.over, self.current = 0.0, -1, -1
        self.press = self.drag = None

    def move_page(self, old, new):
        """Переставляет страницу; видео и звук остаются на своих местах в списке."""
        pages = self.pages()
        new = min(max(new, 0), len(pages) - 1)
        if self.locked or old == new or not 0 <= old < len(pages):
            return
        pages.insert(new, pages.pop(old))
        order = iter(pages)
        items = self.owner.list.items
        items[:] = [next(order) if i.kind == "img" else i for i in items]
        self.current = new
        self.owner.list.wake()
        self.changed.emit()
        self.wake()

    def rotate(self, index):
        pages = self.pages()
        if self.locked or not 0 <= index < len(pages):
            return
        pages[index].turn = (pages[index].turn + 1) % 4
        pages[index].spin = -90.0
        self.changed.emit()
        self.wake()

    def remove(self, index):
        pages = self.pages()
        if self.locked or not 0 <= index < len(pages):
            return
        self.owner.list.items.remove(pages[index])
        self.current = min(self.current, len(pages) - 2)
        self.over = -1
        self.owner.list.wake()
        self.changed.emit()
        self.wake()

    def step(self):
        moving = False
        if self.drag is not None:
            edge = 40
            y = self.point.y()
            if y < edge:
                self.scroll_to(self.scroll - (edge - y) / 3)
                self.follow()
            elif y > self.height() - edge:
                self.scroll_to(self.scroll + (y - self.height() + edge) / 3)
                self.follow()
            moving = True
        now = time.monotonic()
        for index, item in enumerate(self.pages()):
            goal = self.goal(index)
            if item is self.drag:
                goal = self.point - self.grab + QPointF(0, self.scroll)
                item.tx, item.ty = goal.x(), goal.y()
            elif item.tx is None:
                item.tx, item.ty = goal.x(), goal.y()
            elif now < item.born:
                moving = True
            elif abs(item.tx - goal.x()) + abs(item.ty - goal.y()) > .6:
                item.tx += (goal.x() - item.tx) * .24
                item.ty += (goal.y() - item.ty) * .24
                moving = True
            else:
                item.tx, item.ty = goal.x(), goal.y()
            if abs(item.spin) > .5:
                item.spin *= .76
                moving = True
            else:
                item.spin = 0.0
            moving = moving or now - item.born < .45
        self.update()
        if not moving or not self.isVisible():
            self.timer.stop()

    # --- мышь и клавиши ---
    def index_at(self, point):
        """Номер плитки под курсором; len(pages) означает плитку «+»."""
        columns = self.columns()
        column = min(max(int(point.x() // (self.width() / columns)), 0), columns - 1)
        index = int((point.y() + self.scroll) // CELL_H) * columns + column
        return index if 0 <= index <= len(self.pages()) else -1

    def sheet(self, item):
        """Лист и картинка на нём в координатах плитки (центр в нуле), как выйдет в PDF."""
        owner = self.owner
        width, height = item.dims
        if item.turn % 2:
            width, height = height, width
        page = owner.option("pdf_page")
        turn = owner.option("pdf_turn") if page != "photo" else "auto"
        sheet_w, sheet_h, x, y, w, h = pdfmaker.layout(width, height, 96, page,
                                                       owner.option("pdf_margin"), turn)
        scale = min((CELL_W - 20) / sheet_w, (CELL_H - 18) / sheet_h)
        outer = QRectF(-sheet_w * scale / 2, -sheet_h * scale / 2, sheet_w * scale, sheet_h * scale)
        inner = QRectF(outer.left() + x * scale, outer.top() + y * scale, w * scale, h * scale)
        return outer, inner

    def actions(self, item):
        """Кнопки «повернуть» и «убрать» в углу плитки."""
        outer = self.sheet(item)[0].translated(item.tx, item.ty - self.scroll)
        right = min(outer.right() + 6, self.width() - 2.0)
        top = max(outer.top() - 6, 0.0)
        return QRectF(right - 50, top, 24, 24), QRectF(right - 24, top, 24, 24)

    def hit(self, point):
        """(номер, что именно: «rot», «del», «page», «add» или пусто)."""
        index = self.index_at(point)
        pages = self.pages()
        if index == len(pages):
            return index, "add"
        if index < 0 or pages[index].tx is None:
            return -1, ""
        turn, drop = self.actions(pages[index])
        if turn.contains(point):
            return index, "rot"
        if drop.contains(point):
            return index, "del"
        return index, "page"

    def follow(self):
        pages = self.pages()
        if self.drag not in pages:
            return
        new = self.index_at(self.point)
        old = pages.index(self.drag)
        if 0 <= new and min(new, len(pages) - 1) != old:
            self.move_page(old, new)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.locked:
            return
        self.setFocus(Qt.MouseFocusReason)
        index, what = self.hit(event.position())
        if what == "add":
            self.more.emit()
        elif what == "rot":
            self.rotate(index)
        elif what == "del":
            self.remove(index)
        elif what == "page":
            item = self.pages()[index]
            self.current = index
            self.press = (item, event.position())
            self.grab = event.position() - QPointF(item.tx, item.ty - self.scroll)
        self.update()

    def mouseMoveEvent(self, event):
        self.point = event.position()
        if self.press and self.drag is None and (self.point - self.press[1]).manhattanLength() > 7:
            self.drag = self.press[0]
            self.setCursor(Qt.ClosedHandCursor)
            self.wake()
        if self.drag is not None:
            self.follow()
        else:
            index, what = self.hit(self.point)
            self.over = index
            self.setCursor(Qt.OpenHandCursor if what == "page" else
                           Qt.PointingHandCursor if what else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, _):
        self.press = self.drag = None
        self.setCursor(Qt.ArrowCursor)
        self.wake()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def wheelEvent(self, event):
        self.scroll_to(self.scroll - event.angleDelta().y() / 2)
        if self.drag is not None:
            self.follow()

    def keyPressEvent(self, event):
        key, ctrl = event.key(), event.modifiers() & Qt.ControlModifier
        steps = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self.columns(),
                 Qt.Key_Down: self.columns()}
        count = len(self.pages())
        if key in steps and count:
            if ctrl and self.current >= 0:
                self.move_page(self.current, self.current + steps[key])
            else:
                self.current = min(max(self.current + steps[key], 0), count - 1)
            top = self.current // self.columns() * CELL_H
            self.scroll_to(min(max(self.scroll, top + CELL_H - self.height()), top))
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove(self.current)
        elif key in (Qt.Key_R, 0x041A):  # R и русская К на той же клавише
            self.rotate(self.current)
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, _):
        if time.monotonic() - self.entered > .8:  # при смене размера плитки встают сразу
            for item in self.pages():
                item.tx = None
        self.wake()

    def showEvent(self, _):
        self.wake()

    # --- рисунок ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        pages = self.pages()
        number, start = {}, 1
        for item in pages:
            number[item.id] = start
            start += 0 if item.bad else item.pages
        place = self.goal(len(pages)) - QPointF(0, self.scroll)
        box = QRectF(place.x() - 56, place.y() - 44, 112, 88)
        p.setPen(QPen(QColor(T["ac" if self.over == len(pages) else "mu"]), 1.4, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 10, 10)
        p.setFont(font(24, False))
        p.drawText(box, Qt.AlignCenter, "+")
        order = [i for i in pages if i is not self.drag]
        if self.drag in pages:
            order.append(self.drag)  # поднятая плитка рисуется поверх
        for item in order:
            if item.tx is None:
                goal = self.goal(pages.index(item))
                item.tx, item.ty = goal.x(), goal.y()
            y = item.ty - self.scroll
            if y < -CELL_H or y > self.height() + CELL_H:
                continue
            self.paint_page(p, item, pages.index(item), number[item.id])

    def paint_page(self, p, item, index, number):
        age = min(max(time.monotonic() - item.born, 0) / .4, 1.0)
        outer, inner = self.sheet(item)
        lifted = item is self.drag
        p.save()
        p.setOpacity(.25 + .75 * age)
        p.translate(item.tx, item.ty - self.scroll)
        if lifted:
            p.scale(1.07, 1.07)
        p.setPen(Qt.NoPen)
        for spread in (8, 5, 2):
            p.setBrush(QColor(0, 0, 0, 24 if lifted else 14))
            p.drawRoundedRect(outer.adjusted(-spread, -spread + 5, spread, spread + 5), 12, 12)
        p.save()
        p.rotate(item.spin)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(outer, 6, 6)
        shape = QPainterPath()
        shape.addRoundedRect(outer, 6, 6)
        p.setClipPath(shape)
        if item.sheet is not None:
            p.translate(inner.center())
            p.rotate(item.turn * 90)
            w, h = inner.width(), inner.height()
            if item.turn % 2:
                w, h = h, w
            p.drawImage(QRectF(-w / 2, -h / 2, w, h), item.sheet)
        p.restore()
        if item.bad or item.sheet is None:
            p.setFont(font(11))
            p.setPen(QColor(T["bad"] if item.bad else "#77716A"))
            p.drawText(outer.adjusted(6, 6, -6, -6), Qt.AlignCenter | Qt.TextWordWrap,
                       "не открылся" if item.bad else "читаю…")
        if lifted or (index == self.current and self.hasFocus()):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2.4))
            p.drawRoundedRect(outer.adjusted(-2, -2, 2, 2), 8, 8)
        badge = QRectF(outer.left() - 5, outer.top() - 5, 22 if number < 100 else 28, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(badge, 10, 10)
        p.setPen(QColor(T["on"]))
        p.setFont(font(11))
        p.drawText(badge, Qt.AlignCenter, str(number))
        if item.pages > 1:
            tag = QRectF(outer.right() - 46, outer.bottom() - 18, 44, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            p.drawRoundedRect(tag, 8, 8)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(10))
            p.drawText(tag, Qt.AlignCenter, f"{item.pages} стр.")
        p.restore()
        if index == self.over and self.drag is None and not self.locked:
            turn, drop = self.actions(item)
            for box, text in ((turn, "↻"), (drop, "✕")):
                hot = box.contains(self.point)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if hot else QColor(0, 0, 0, 200))
                p.drawEllipse(box)
                p.setPen(QColor(T["on"] if hot else "#FFFFFF"))
                p.setFont(font(13))
                p.drawText(box, Qt.AlignCenter, text)
