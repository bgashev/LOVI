"""Конвертер «Витрина»: полка файлов сверху, форматы стеклянными объектами, внизу капсулы.

Фото, видео и звук живут в своих вкладках. Фото можно собрать в один PDF в порядке
списка. Ход работы и отчёт показывает «Мозаика»."""
import os
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen)
from PySide6.QtWidgets import QFileDialog, QLineEdit, QMenu, QWidget

from . import pace
from . import stats
from . import convert, farewell, pdfmaker
from .clip import round_menu
from .depth import IconButton
from .lighttable import Table, Weigh, Weigher
from .loader import card
from .menusigns import dress
from .parts import font
from .showcase import AddKey, GlassSegmented, Strip, glass, glass_lens, sign
from .convertlayers import Stage
from .sand import COLORS, KIND_NAMES, Unit
from .smart import halt
from .widgets import corner, T, groove, animate, button, label, window_shape

TOP, BOTTOM, SIDE = 52, 78, 24
ROW, GAP = 60, 8  # высота полки файлов и зазор между карточками
CARD = 206  # уже этого карточка не бывает: полка начинает прокручиваться
TABS = {"img": "Фото", "vid": "Видео", "aud": "Звук"}
DEFAULTS = {"img": "JPG", "vid": "MP4", "aud": "MP3"}
QUALITY = (("max", "Максимум"), ("great", "Отличное"), ("light", "Лёгкое"))
BITRATE = (("320", "320"), ("256", "256"), ("192", "192"), ("128", "128"))
OPTIONS = {  # ключ: (подпись, варианты, значение по умолчанию)
    "img_quality": ("Качество", QUALITY, "great"),
    "img_size": ("Размер", (("orig", "Как есть"), ("2048", "2048"), ("1080", "1080"), ("half", "50 %")), "orig"),
    "pdf_page": ("Лист", (("photo", "По фото"), ("a4", "A4"), ("a3", "A3")), "photo"),
    "pdf_margin": ("Поля", (("none", "Без"), ("thin", "Узкие"), ("normal", "Обычные")), "none"),
    "pdf_turn": ("Разворот", (("auto", "Сам"), ("port", "Книжный"), ("land", "Альбом")), "auto"),
    "vid_quality": ("Качество", QUALITY, "great"),
    "vid_size": ("Размер", (("orig", "Как есть"), ("1080", "1080p"), ("720", "720p"), ("480", "480p")), "orig"),
    "vid_bitrate": ("Битрейт", BITRATE, "192"),
    "gif_width": ("Ширина", (("320", "320"), ("480", "480"), ("720", "720")), "480"),
    "gif_fps": ("Кадров/с", (("10", "10"), ("15", "15"), ("24", "24")), "15"),
    "aud_bitrate": ("Битрейт", BITRATE, "320"),
    "aud_rate": ("Частота", (("orig", "Как есть"), ("48000", "48 кГц"), ("44100", "44,1 кГц")), "orig"),
}


def plural(count, one, few, many):
    if count % 10 == 1 and count % 100 != 11:
        return f"{count} {one}"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return f"{count} {few}"
    return f"{count} {many}"


def weight(size):
    if size >= 1073741824:
        return f"{size / 1073741824:.1f}".replace(".", ",") + " ГБ"
    if size >= 1048576:
        return f"{size / 1048576:.1f}".replace(".", ",") + " МБ"
    return f"{max(round(size / 1024), 1)} КБ"


def clock(value):
    value = int(value)
    hours = f"{value // 3600}:" if value >= 3600 else ""
    return f"{hours}{value % 3600 // 60:0{2 if hours else 1}d}:{value % 60:02d}"


def files(count):
    return plural(count, "файл", "файла", "файлов")


def natural(text):
    """Порядок «2, 10», а не «10, 2»."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.casefold())
            for p in re.split(r"(\d+)", text) if p]


class Item:
    count = 0

    def __init__(self, path, kind="img"):
        Item.count += 1
        self.id, self.path, self.name, self.kind = Item.count, path, os.path.basename(path), kind
        self.ext = os.path.splitext(path)[1][1:].upper()[:4]
        self.thumb, self.pages, self.bad, self.duration = None, 1, "", 0.0
        self.y, self.born = None, time.monotonic()
        self.sheet, self.dims, self.turn = None, (4, 3), 0  # превью и поворот страницы PDF
        self.tx, self.ty, self.spin = None, None, 0.0
        try:
            stat = os.stat(path)
            self.size, self.when = stat.st_size, stat.st_mtime
        except OSError:
            self.size, self.when = 0, 0.0
        self.meta = f"{KIND_NAMES[kind]} · {weight(self.size)}"


def read_file(path, kind):
    """Что показать в строке списка: миниатюра, размеры, длительность."""
    if kind == "img":
        data, w, h, width, height, pages = pdfmaker.thumbnail(path)
        return dict(pixels=(data, w, h), note=f"{width}×{height}", pages=pages,
                    sheet=pdfmaker.miniature(path), dims=(width, height))
    if path.lower().endswith(".gif"):
        data, w, h, width, height, _ = pdfmaker.thumbnail(path)
        info = convert.probe(path)
        return dict(pixels=(data, w, h), note=f"{width}×{height}", duration=info["duration"])
    info = convert.probe(path)
    if kind == "vid" and not info["video"]:
        raise convert.Failed("в файле нет картинки")
    if kind == "aud" and not info["audio"]:
        raise convert.Failed("в файле нет звука")
    result = dict(duration=info["duration"], note=clock(info["duration"]))
    if kind == "vid":
        result["png"] = convert.video_frame(path, info["duration"])
    return result


class Reader(QObject):
    """Файлы читаются в стороне, по одному: окно не замирает на большой пачке."""
    ready = Signal(int, object)

    def __init__(self):
        super().__init__()
        self.queue, self.busy, self.lock = [], False, threading.Lock()

    def add(self, items):
        with self.lock:
            self.queue += [(i.id, i.path, i.kind) for i in items]
            if self.busy or not self.queue:
                return
            self.busy = True
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.busy = False
                    return
                number, path, kind = self.queue.pop(0)
            try:
                result = read_file(path, kind)
            except convert.Failed as error:
                result = str(error)
            except Exception as error:
                result = pdfmaker.reason(error)
            try:
                self.ready.emit(number, result)
            except RuntimeError:  # окно уже закрыто
                return


class PageList(QWidget):
    changed = Signal()

    picked = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.items, self.scroll, self.over, self.current = [], 0.0, -1, -1
        self.press, self.drag, self.drag_x, self.grab_dx = None, None, 0.0, 0.0
        self.locked, self.hold = False, 0.0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Файлы по порядку")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    # --- состав и порядок ---
    def wake(self):
        if not self.timer.isActive():
            pace.steady(self.timer).start()
        self.update()

    def card_width(self):
        count = max(len(self.items), 1)
        return max(CARD, min(290, (self.width() - GAP * (count - 1)) / count))

    def top(self, index):
        """Место карточки на полке (по горизонтали)."""
        return index * (self.card_width() + GAP)

    def room(self):
        return max(round(len(self.items) * (self.card_width() + GAP) - GAP - self.width()), 0)

    def scroll_to(self, value):
        self.scroll = min(max(value, 0.0), float(self.room()))
        self.update()

    def reveal(self, index):
        if self.top(index) < self.scroll:
            self.scroll_to(self.top(index))
        elif self.top(index) + self.card_width() > self.scroll + self.width():
            self.scroll_to(self.top(index) + self.card_width() - self.width())

    def move_item(self, old, new):
        new = min(max(new, 0), len(self.items) - 1)
        if self.locked or old == new or not 0 <= old < len(self.items):
            return
        self.items.insert(new, self.items.pop(old))
        self.current = new
        self.wake()
        self.changed.emit()

    def remove(self, index):
        if self.locked or not 0 <= index < len(self.items):
            return
        if self.isVisible():
            self.crumble(index)
        del self.items[index]
        self.current = min(self.current, len(self.items) - 1)
        self.over = -1
        self.scroll_to(self.scroll)
        self.wake()
        self.changed.emit()

    def crumble(self, index):
        """Строка осыпается песком; соседи съезжаются чуть позже."""
        item = self.items[index]
        row = self.spot(index).intersected(self.rect())
        if row.isEmpty():
            return
        image = farewell.snapshot(self, row)
        self.owner.dust.add(image, self.mapTo(self.owner, row.topLeft()), item.id)
        self.hold = time.monotonic() + farewell.SAND_TIME * .55

    def spot(self, index):
        """Прямоугольник карточки в координатах полки; item.y — её место с учётом анимации."""
        item = self.items[index]
        x = (self.top(index) if item.y is None else item.y) - self.scroll
        return QRect(round(x), 0, round(self.card_width()), ROW)

    def sort(self, kind):
        if self.locked:
            return
        if kind == "name":
            self.items.sort(key=lambda i: natural(i.name))
        elif kind == "date":
            self.items.sort(key=lambda i: (i.when, natural(i.name)))
        else:
            self.items.reverse()
        self.current = -1
        self.scroll_to(0)
        self.wake()
        self.changed.emit()

    def step(self):
        moving = False
        if self.drag is not None:
            edge = 40
            if self.drag_x < edge:
                self.scroll_to(self.scroll - (edge - self.drag_x) / 3)
                self.follow()
            elif self.drag_x > self.width() - edge:
                self.scroll_to(self.scroll + (self.drag_x - self.width() + edge) / 3)
                self.follow()
            moving = True
        now = time.monotonic()
        for index, item in enumerate(self.items):
            goal = self.top(index)
            if item is self.drag:
                item.y = self.drag_x - self.grab_dx + self.scroll
            elif item.y is None:
                item.y = goal
            elif now < self.hold:
                moving = True
            elif abs(item.y - goal) > .4:
                item.y += (goal - item.y) * .26
                moving = True
            else:
                item.y = goal
            moving = moving or now - item.born < .45
        self.update()
        if not moving:
            self.timer.stop()

    # --- мышь и клавиши ---
    def index_at(self, x):
        place, wide = x + self.scroll, self.card_width()
        index = int(place // (wide + GAP))
        return index if 0 <= index < len(self.items) and place - self.top(index) <= wide else -1

    def cross(self, index):
        return QRectF(self.top(index) - self.scroll + self.card_width() - 34, ROW / 2 - 18, 30, 30)

    def follow(self):
        """Перетаскиваемая карточка занимает место, над которым она сейчас."""
        wide = self.card_width()
        middle = self.drag_x - self.grab_dx + self.scroll + wide / 2
        old = self.items.index(self.drag)
        new = min(max(int(middle // (wide + GAP)), 0), len(self.items) - 1)
        if new != old:
            self.items.insert(new, self.items.pop(old))
            self.current = new
            self.changed.emit()

    def mousePressEvent(self, event):
        index = self.index_at(event.position().x())
        if event.button() != Qt.LeftButton or index < 0 or self.locked:
            return
        self.setFocus()
        if self.cross(index).contains(event.position()):
            return self.remove(index)
        self.current = index
        self.press = (event.position(), self.items[index])
        self.picked.emit(self.items[index])
        self.update()

    def mouseMoveEvent(self, event):
        x = event.position().x()
        self.over = self.index_at(x)
        if self.drag is None and self.press and (event.position() - self.press[0]).manhattanLength() > 6:
            self.drag = self.press[1]
            row = self.items.index(self.drag)
            self.grab_dx = self.press[0].x() - (self.top(row) - self.scroll)
            self.setCursor(Qt.ClosedHandCursor)
        if self.drag is not None:
            self.drag_x = x
            self.follow()
            self.wake()
        else:
            on_cross = self.over >= 0 and self.cross(self.over).contains(event.position())
            self.setCursor(Qt.ArrowCursor if self.over < 0 or self.locked else
                           Qt.PointingHandCursor if on_cross else Qt.OpenHandCursor)
            self.update()

    def mouseReleaseEvent(self, _):
        self.press, self.drag = None, None
        self.setCursor(Qt.ArrowCursor)
        self.wake()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def wheelEvent(self, event):
        if self.coast is None:
            from .coast import Coast

            def go(value):
                self.scroll_to(value)
                if self.drag is not None:
                    self.follow()
            self.coast = Coast(self, lambda: self.scroll, go, lambda: (0, self.room()))
        turn = event.angleDelta()
        self.coast.wheel(event, 96, turn.y() or turn.x())

    coast = None

    def keyPressEvent(self, event):
        key, ctrl = event.key(), event.modifiers() & Qt.ControlModifier
        if key in (Qt.Key_Left, Qt.Key_Right) and self.items:
            step = -1 if key == Qt.Key_Left else 1
            if ctrl and self.current >= 0:
                self.move_item(self.current, self.current + step)
            else:
                self.current = min(max(self.current + step, 0), len(self.items) - 1)
            self.reveal(self.current)
            self.update()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove(self.current)
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, _):
        self.scroll_to(self.scroll)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        order = [i for i in self.items if i is not self.drag]
        if self.drag is not None:
            order.append(self.drag)  # поднятая строка рисуется поверх
        number, start = {}, 1
        for item in self.items:
            if item.kind == "img":
                number[item.id] = start
                start += 0 if item.bad else item.pages
        wide = self.card_width()
        for item in order:
            index = self.items.index(item)
            x = (self.top(index) if item.y is None else item.y) - self.scroll
            if x > self.width() or x + wide < 0:
                continue
            age = min(max(time.monotonic() - item.born, 0) / .4, 1.0)
            eased = 1 - (1 - age) ** 3
            p.save()
            p.setOpacity(eased)
            lifted = item is self.drag
            numbered = item.kind == "img" and self.owner.fmt("img") == "PDF"
            rect = QRectF(x + 1, 1 + (1 - eased) * 14 - (1 if lifted else 0), wide - 2, ROW - 9)
            card(p, rect, 17)
            if lifted or (index == self.current and self.hasFocus()):
                p.setPen(QPen(QColor(T["ac"]), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect, 17, 17)
            art = QRectF(rect.left() + 8, rect.center().y() - 18, 36, 36)
            clip = QPainterPath()
            clip.addRoundedRect(art, 11, 11)
            if item.thumb is not None:
                p.save()
                p.setClipPath(clip)
                p.drawImage(art, item.thumb)
                p.restore()
            else:
                shade = QLinearGradient(art.topLeft(), art.bottomRight())
                shade.setColorAt(0, QColor(COLORS[item.kind][0]))
                shade.setColorAt(1, QColor(COLORS[item.kind][1]))
                p.fillPath(clip, shade)
                p.setPen(QColor("#fff"))
                p.setFont(font(10))
                p.drawText(art, Qt.AlignCenter, item.ext)
            if numbered:  # номер страницы будущего PDF
                badge = QRectF(art.right() - 12, art.bottom() - 11, 18, 15)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft" if item.bad else "ac"]))
                p.drawRoundedRect(badge, 7, 7)
                p.setPen(QColor(T["bad" if item.bad else "on"]))
                p.setFont(font(8))
                p.drawText(badge, Qt.AlignCenter, "!" if item.bad else str(number[item.id]))
            left = art.right() + 10
            room = rect.right() - left - 32
            p.setFont(font(12))
            p.setPen(QColor(T["fg"]))
            name = QFontMetricsF(p.font()).elidedText(item.name, Qt.ElideMiddle, room)
            p.drawText(QRectF(left, rect.top() + 8, room, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.setFont(font(11, False))
            p.setPen(QColor(T["bad" if item.bad else "mu"]))
            meta = QFontMetricsF(p.font()).elidedText(item.bad or item.meta, Qt.ElideRight, room)
            p.drawText(QRectF(left, rect.top() + 26, room, 18), Qt.AlignLeft | Qt.AlignVCenter, meta)
            if not self.locked and self.drag is None:
                tone = QColor(T["ac" if index == self.over else "mu"])
                if index != self.over:
                    tone.setAlpha(130)
                p.setPen(QPen(tone, 1.7, Qt.SolidLine, Qt.RoundCap))
                middle = self.cross(index).center()
                for a, b in (((-3.5, -3.5), (3.5, 3.5)), ((3.5, -3.5), (-3.5, 3.5))):
                    p.drawLine(middle + QPointF(*a), middle + QPointF(*b))
            p.restore()
        if self.room():
            total = self.room() + self.width()
            long = max(self.width() * self.width() / total, 40)
            at = (self.width() - long) * self.scroll / self.room()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(QRectF(at, ROW - 3, long, 3), 1.5, 1.5)


class Choice(GlassSegmented):
    """Переключатель, ширина ячеек которого подстраивается под окно."""

    def set_cell(self, width):
        self.cell = width
        self.setFixedSize(width * len(self.buttons), self.high)
        for item in self.buttons:
            item.setFixedSize(width, self.high)
        self.update()


class Slider(QWidget):
    """Общая основа вкладок и плиток: плашка плавно переезжает к выбранному."""
    chosen = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.keys, self.key, self.over = [], "", -1
        self.lens, self.start, self.t, self.anim = QRectF(), QRectF(), 1.0, None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def show_items(self, keys, key):
        same = keys == self.keys
        self.keys = list(keys)
        self.go(key, same and self.isVisible())
        self.update()

    def go(self, key, smooth=True):
        if smooth and key == self.key and self.t >= 1:
            return
        self.start = self.current() if smooth else QRectF()
        self.key = key
        self.setAccessibleName(key)
        halt(self.anim)
        if smooth and not self.start.isEmpty():
            self.t = 0.0
            self.anim = animate(self, 0.0, 1.0, 460, self.put, QEasingCurve.OutCubic)
        else:
            self.t = 1.0
        self.update()

    def put(self, value):
        self.t = value
        self.update()

    def current(self):
        if self.key not in self.keys:
            return QRectF()
        goal = self.rect_of(self.keys.index(self.key))
        if self.t >= 1 or self.start.isEmpty():
            return goal
        a, t = self.start, self.t
        # задний край отстаёт: плашка тянется как капля
        fast, slow = 1 - (1 - t) ** 3, t * t * (3 - 2 * t)
        def mix(x, y, forward):
            return x + (y - x) * (fast if forward else slow)
        right, down = goal.left() >= a.left(), goal.top() >= a.top()
        left = mix(a.left(), goal.left(), not right)
        end = mix(a.right(), goal.right(), right)
        top = mix(a.top(), goal.top(), not down)
        bottom = mix(a.bottom(), goal.bottom(), down)
        return QRectF(left, top, max(end - left, 8), max(bottom - top, 8))

    def index_at(self, point):
        return next((i for i in range(len(self.keys)) if self.rect_of(i).contains(point)), -1)

    def pick(self, index):
        if 0 <= index < len(self.keys):
            self.go(self.keys[index])
            self.chosen.emit(self.keys[index])

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pick(self.index_at(event.position()))

    def mouseMoveEvent(self, event):
        self.over = self.index_at(event.position())
        self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Up: -self.columns, Qt.Key_Right: 1,
                Qt.Key_Down: self.columns}.get(event.key())
        if step and self.key in self.keys:
            self.pick(self.keys.index(self.key) + step)
        else:
            super().keyPressEvent(event)


class Tabs(Slider):
    columns = 1

    def __init__(self, parent):
        super().__init__(parent)
        self.titles = {}

    def rect_of(self, i):
        width = (self.width() - 8) / max(len(self.keys), 1)
        return QRectF(4 + i * width, 4, width, self.height() - 8)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        groove(p, QRectF(self.rect()))
        lens = self.current()
        if not lens.isEmpty():
            glass_lens(p, lens, 11)
        p.setFont(font(12))
        for i, key in enumerate(self.keys):
            rect = self.rect_of(i)
            inside = lens.contains(rect.center())
            p.setPen(QColor(T["fg" if inside or i == self.over else "mu"]))
            p.drawText(rect, Qt.AlignCenter, self.titles.get(key, key))


class Tiles(Slider):
    """Витрина форматов: стеклянный объект, код и подсказка; у выбранного шар загорается."""
    columns = 4

    def __init__(self, parent):
        super().__init__(parent)
        self.notes, self.kind = {}, "img"

    def show_items(self, keys, key):
        self.columns = 3 if len(keys) == 6 else 4
        super().show_items(keys, key)

    def rect_of(self, i):
        lines = max((len(self.keys) + self.columns - 1) // self.columns, 1)
        wide = (self.width() - 10 * (self.columns - 1)) / self.columns
        high = (self.height() - 10 * (lines - 1) - 6) / lines
        return QRectF((i % self.columns) * (wide + 10), (i // self.columns) * (high + 10), wide, high)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        lens = self.current()
        for i in range(len(self.keys)):
            rect = self.rect_of(i).adjusted(1, 1, -1, -1)
            card(p, rect.adjusted(2, 0, -2, -2).translated(0, -1 if i == self.over else 0), 22)
        if not lens.isEmpty():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(lens.adjusted(3, 1, -3, -3), 22, 22)
        for i, key in enumerate(self.keys):
            rect = self.rect_of(i).translated(0, -1 if i == self.over else 0)
            on = lens.contains(rect.center())
            note = self.notes.get(key, "")
            side = min(max(rect.height() - 46, 34), 92)
            top = rect.top() + (rect.height() - side - 36) / 2
            p.drawImage(QRectF(rect.center().x() - side / 2, top, side, side),
                        glass(key, self.kind, on, i == self.over))
            p.setFont(font(14))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(rect.left(), top + side, rect.width(), 20), Qt.AlignCenter, key)
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            short = QFontMetricsF(p.font()).elidedText(note, Qt.ElideRight, rect.width() - 12)
            p.drawText(QRectF(rect.left(), top + side + 19, rect.width(), 16), Qt.AlignCenter, short)


class Range(QWidget):
    """Кусок ролика для GIF: ползунок «Стекло», линза накрывает выбранное; края тянутся."""

    def __init__(self, parent):
        super().__init__(parent)
        self.length, self.a, self.b, self.grab_end = 10.0, 0.0, 6.0, None
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Фрагмент для GIF")

    def set_length(self, length):
        length = max(length, 1.0)
        if abs(length - self.length) > .05:
            self.length, self.a, self.b = length, 0.0, min(6.0, length)
            self.update()

    def track(self):
        return max(self.width() - 118, 60)

    def x(self, value):
        return 3 + (self.track() - 6) * value / self.length

    def value(self, x):
        return min(max((x - 3) / (self.track() - 6) * self.length, 0.0), self.length)

    def move_end(self, end, value):
        least = min(.5, self.length)
        if end == "a":
            self.a = min(max(value, 0.0), self.b - least)
        else:
            self.b = max(min(value, self.length), self.a + least)
        self.update()

    def window_rect(self):
        left, right = self.x(self.a), self.x(self.b)
        if right - left < 30:  # короткий кусок всё равно можно ухватить
            left = min(max((left + right) / 2 - 15, 3), self.track() - 33)
            right = left + 30
        return QRectF(left, 3, right - left, self.height() - 6)

    def mousePressEvent(self, event):
        x, lens = event.position().x(), self.window_rect()
        if lens.left() + 14 < x < lens.right() - 14:  # за середину переезжает весь кусок
            self.grab_end, self.offset = "all", self.value(x) - self.a
            return
        value = self.value(x)
        self.grab_end = "a" if abs(value - self.a) < abs(value - self.b) else "b"
        self.move_end(self.grab_end, value)

    def mouseMoveEvent(self, event):
        value = self.value(event.position().x())
        if self.grab_end == "all":
            long = self.b - self.a
            self.a = min(max(value - self.offset, 0.0), self.length - long)
            self.b = self.a + long
            self.update()
        elif self.grab_end:
            self.move_end(self.grab_end, value)

    def mouseReleaseEvent(self, _):
        self.grab_end = None

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -.5, Qt.Key_Right: .5}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        end = "a" if event.modifiers() & Qt.ShiftModifier else "b"
        self.move_end(end, getattr(self, end) + step)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.paint_glass(p)
        p.setFont(font(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(self.track() + 10, 0, 108, self.height()), Qt.AlignRight | Qt.AlignVCenter,
                   f"{clock(self.a)} – {clock(self.b)} · {self.b - self.a:.0f} с")

    def paint_glass(self, p):
        """Дорожка с засечками и линза над выбранным куском."""
        groove(p, QRectF(0, 0, self.track(), self.height()), 14)
        lens = self.window_rect()
        mark = QColor(T["mu"])
        mark.setAlpha(70)
        p.setPen(QPen(mark, 1.4, Qt.SolidLine, Qt.RoundCap))
        for n in range(1, int((self.track() - 12) // 11)):  # засечки-кадры
            x = 6 + n * 11
            if not lens.left() - 3 < x < lens.right() + 3:
                p.drawLine(QPointF(x, self.height() / 2 - 4), QPointF(x, self.height() / 2 + 4))
        glass_lens(p, lens, 11)
        p.setPen(QPen(QColor(T["ac"]), 2.4, Qt.SolidLine, Qt.RoundCap))
        for x in (lens.left() + 7, lens.right() - 7):
            p.drawLine(QPointF(x, lens.center().y() - 6), QPointF(x, lens.center().y() + 6))


class Converter(QWidget):
    compress = Signal(str)   # готовый PDF уходит в компрессор
    emptied = Signal()       # список пуст: вернуть пустой экран раздела
    busy = Signal()          # открылся или закрылся «Мозаика»
    report = Signal(int, int, str, object)

    def __init__(self, parent, settings, save):
        super().__init__(parent)
        self.settings, self.save = settings, save
        self.state, self.job, self.tab = "setup", 0, "img"
        self.stop_event, self.worker, self.custom_name = None, None, False
        self.reader = Reader()
        self.reader.ready.connect(self.on_read)
        self.weigher = Weigher()
        self.weigher.ready.connect(self.on_weighed)
        self.table_on, self.before_pdf = False, ""
        self.report.connect(self.on_report)
        self.dust = farewell.Dust(self)
        self.build()
        self.refresh()
        self.hide()

    # --- сборка экрана ---
    def build(self):
        self.title = label("", "head")
        self.title.setParent(self)
        self.clear_btn = IconButton("trash", "Очистить", 44)
        self.clear_btn.clicked.connect(lambda _=False: self.clear())
        self.clear_btn.setParent(self)
        self.sorts = []
        for key, text in (("name", "По имени"), ("date", "По дате"), ("flip", "Наоборот")):
            item = button(text, "chip", lambda key=key: self.list.sort(key))
            item.setParent(self)
            self.sorts.append(item)
        self.list = PageList(self)
        self.list.changed.connect(self.refresh)
        self.list.picked.connect(lambda item: self.set_tab(item.kind))
        self.add_btn = AddKey("Добавить")
        self.add_btn.clicked.connect(lambda _=False: self.browse())
        self.add_btn.setParent(self)
        self.dest_btn = IconButton("folder", "Куда сохранить", 44)
        self.dest_btn.clicked.connect(lambda _=False: self.dest_menu())
        self.dest_btn.setParent(self)

        self.tabs = Tabs(self)
        self.tabs.chosen.connect(self.set_tab)
        self.tiles = Tiles(self)
        self.tiles.chosen.connect(self.set_format)
        self.rows, self.strips = {}, {}
        for key, (text, options, default) in OPTIONS.items():
            caption = label(text, "muted")
            caption.setParent(self)
            value = self.settings.get("conv_" + key)
            value = value if value in dict(options) else default
            control = Choice(options, value, 70, 30, True)  # он же стоит на «Световом столе»
            control.setParent(self)
            control.changed.connect(lambda v, key=key: self.set_option(key, v))
            self.rows[key] = (caption, control)
            if not key.startswith("pdf_"):
                strip = Strip(key, text, options, value, self)
                strip.changed.connect(lambda v, key=key: self.set_option(key, v))
                self.strips[key] = strip
        caption = label("Фрагмент", "muted")
        caption.setParent(self)
        self.range = Range(self)
        self.rows["gif_range"] = (caption, self.range)
        caption = label("Имя PDF", "muted")
        caption.setParent(self)
        self.name = QLineEdit(self)
        self.name.setObjectName("search")
        self.name.setStyleSheet("min-height: 26px; border-radius: 15px;")
        self.name.setMaxLength(120)
        self.name.textEdited.connect(lambda text: setattr(self, "custom_name", bool(text.strip())))
        self.rows["pdf_name"] = (caption, self.name)

        self.dest_label = label("Куда", "muted")
        self.dest_label.setParent(self)
        own = self.settings.get("conv_dest") == "own" and self.settings.get("conv_folder")
        self.dest = Choice((("near", "Рядом с оригиналом"), ("own", "Своя папка…")),
                           "own" if own else "near", 140, 30, True)
        self.dest.setParent(self)
        self.dest.changed.connect(self.pick_destination)
        self.note = label("", "bad")
        self.sum_title = label("Превращаем в", "muted")
        self.sum = label("", "name")
        for item in (self.note, self.sum_title, self.sum):
            item.setParent(self)
        for item in (self.sum_title, self.sum, self.dest, self.dest_label):
            item.hide()
        self.go = button("", "go", self.start)
        self.go.setParent(self)

        # «Световой стол»: сборка PDF
        self.table = Table(self)
        self.table.changed.connect(self.refresh)
        self.table.more.connect(self.browse)
        self.weigh = Weigh(self)
        self.weigh.changed.connect(lambda _: self.refresh())
        self.back_btn = button("← Форматы", "chip", self.leave_table)
        self.restore_btn = button("Вернуть всё", "chip", self.restore_pages)
        self.wipe_btn = button("Очистить", "chip", self.clear)
        self.others_btn = button("", "chip", self.show_others)
        for item in (self.back_btn, self.restore_btn, self.wipe_btn, self.others_btn):
            item.setParent(self)
        for item in (self.table, self.weigh, self.back_btn, self.restore_btn, self.wipe_btn,
                     self.others_btn):
            item.hide()
        self.backup = []

        self.stage = Stage(self)
        self.stage.cancel_btn.clicked.connect(self.cancel)
        self.stage.open_btn.clicked.connect(self.show_result)
        self.stage.pack_btn.clicked.connect(self.pack_result)
        self.stage.again_btn.clicked.connect(self.clear)
        self.stage.on_open = self.open_unit

    def panel(self):
        """Всё между заголовком и нижними капсулами."""
        return QRectF(SIDE, TOP - 4, self.width() - 2 * SIDE, self.height() - TOP - 68)

    def docks(self):
        """Две капсулы внизу: действия и запуск."""
        high, y = 56, self.height() - 68
        tools = 124 + 13 + 44 * 2 + 12
        wide = min(max(self.go.sizeHint().width() + 40, 230), self.width() - 2 * SIDE - tools - 24)
        x = (self.width() - tools - 12 - wide - 12) / 2
        return (QRect(round(x), y, tools, high), QRect(round(x) + tools + 12, y, round(wide) + 12, high))

    def set_option(self, key, value):
        self.save("conv_" + key, value)
        if key in self.strips:  # обе формы одной настройки держим в согласии
            twin = self.rows[key][1]
            twin.blockSignals(True)  # select() сам шлёт changed: иначе бесконечный круг
            twin.select(value)
            twin.blockSignals(False)
            self.strips[key].select(value)
        self.refresh()

    def dest_menu(self):
        menu = round_menu(QMenu(self))
        own = self.dest.key() == "own"
        for key, text in (("near", "Рядом с оригиналом"), ("own", "Своя папка…")):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked((key == "own") == own)
            action.triggered.connect(lambda _=False, key=key: (self.dest.select(key), self.refresh()))
        dress(menu)
        menu.exec(self.dest_btn.mapToGlobal(QPoint(0, -76)))

    def table_rects(self):
        side = QRectF(self.width() - SIDE - 290, TOP + 38, 290, self.height() - TOP - BOTTOM - 38)
        return QRectF(SIDE, side.top(), side.left() - 14 - SIDE, side.height()), side

    def place_table(self):
        grid, side = (r.toRect() for r in self.table_rects())
        x = SIDE
        for item in (self.back_btn,):
            item.setGeometry(x, TOP - 2, item.sizeHint().width(), 28)
            x += item.width() + 12
        title_x = x
        x = self.width() - SIDE
        for item in (self.wipe_btn, self.restore_btn, *reversed(self.sorts)):
            if item.isHidden():
                continue
            width = item.sizeHint().width()
            x -= width
            item.setGeometry(x, TOP - 2, width, 28)
            x -= 6
        self.title.setGeometry(title_x, TOP - 3, max(x - title_x - 6, 0), 30)
        self.table.setGeometry(grid.adjusted(4, 4, -4, -4))
        inner = side.adjusted(14, 14, -14, -14)
        x, w, y = inner.left(), inner.width(), inner.top()
        for key in ("pdf_name", "pdf_page", "pdf_margin", "pdf_turn"):
            caption, control = self.rows[key]
            if control.isHidden():
                continue
            caption.setGeometry(x + 2, y, 62, 30)
            if isinstance(control, Choice):
                control.set_cell((w - 66) // len(control.buttons))
                control.move(x + 66, y)
            else:
                control.setGeometry(x + 66, y, w - 66, 30)
            y += 36
        foot = inner.bottom() + 1 - 44
        dest_y = foot - 50
        self.weigh.setGeometry(x, y + 2, w, min(Weigh.HIGH, max(dest_y - y - 8, 0)))
        others = not self.others_btn.isHidden()
        if others:
            self.others_btn.setGeometry(grid.left(), grid.bottom() + 8, self.others_btn.sizeHint().width(), 28)
        self.dest_label.setGeometry(x + 2, dest_y, 62, 30)
        self.dest.set_cell((w - 66) // 2)
        self.dest.move(x + 66, dest_y)
        self.note.setGeometry(x + 2, foot - 19, w - 4, 17)
        self.go.setGeometry(x, foot, w, 44)
        self.update()

    def resizeEvent(self, _=None):
        self.stage.setGeometry(self.rect())
        if self.table_on:
            self.place_table()
            return
        panel = self.panel().toRect()
        x, w = panel.left(), panel.width()
        count = len(self.tabs.keys) or 1
        tabs = min(104 * count, w - 150)
        self.tabs.setGeometry(x + w - tabs, TOP - 3, tabs, 34)
        right = x + w - tabs - 10
        for item in reversed(self.sorts):
            if item.isHidden():
                continue
            width = item.sizeHint().width()
            right -= width
            item.setGeometry(right, TOP, width, 28)
            right -= 6
        self.title.setGeometry(x, TOP - 3, max(right - x - 6, 60), 32)
        self.list.setGeometry(x, TOP + 40, w, ROW)

        # настройки полосами: по две в ряд, одиночная и «Фрагмент» на всю ширину
        lines, pair = [], []
        for key in self.visible_rows():
            if key == "gif_range":
                lines.append([key])
            elif key in self.strips:
                pair.append(key)
                if len(pair) == 2:
                    lines.append(pair)
                    pair = []
        if pair:
            lines.append(pair)
        bottom = panel.bottom() + 1
        y = bottom - len(lines) * 56 - 2
        top = TOP + 40 + ROW + 8
        self.tiles.setGeometry(x, top, w, max(y - top - 8, 80))
        for line in lines:
            wide = (w - 8 * (len(line) - 1)) // len(line)
            for n, key in enumerate(line):
                if key == "gif_range":
                    self.range.setGeometry(x + 128, y + 6, w - 138, 34)
                else:
                    self.strips[key].setGeometry(x + n * (wide + 8), y, wide, 50)
            y += 56
        left, right = self.docks()
        cx = left.left() + 6
        self.add_btn.setGeometry(cx, left.top() + 6, 124, 44)
        cx += 124 + 13
        for item in (self.dest_btn, self.clear_btn):
            item.setGeometry(cx, left.top() + 6, 44, 44)
            cx += 44
        self.go.setGeometry(right.adjusted(6, 6, -6, -6))
        self.note.setGeometry(x, self.height() - 17, w, 16)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect(), corner(self)),
                   QColor(T["bg"]))
        p.setPen(Qt.NoPen)
        if self.table_on:
            p.setBrush(QColor(T["card"]))
            for panel in self.table_rects():
                p.drawRoundedRect(panel, 26, 26)
            return
        left, right = self.docks()
        card(p, QRectF(left), 28)
        card(p, QRectF(right), 28)
        p.setPen(QPen(QColor(T["line"]), 1))
        x = left.left() + 6 + 124 + 6.5
        p.drawLine(QPointF(x, left.center().y() - 11), QPointF(x, left.center().y() + 11))
        for line_key in ("gif_range",):
            if self.rows[line_key][1].isVisible():
                top = self.range.y() - 5
                card(p, QRectF(SIDE + 3, top, self.width() - 2 * SIDE - 6, 44), 18)
                sign(p, "film", QRectF(SIDE + 18, top + 13, 18, 18), T["mu"])
                p.setFont(font(13))
                p.setPen(QColor(T["fg"]))
                p.drawText(QRectF(SIDE + 44, top, 90, 44), Qt.AlignLeft | Qt.AlignVCenter, "Фрагмент")

    def recolor(self):
        self.stage.recolor()
        self.update()

    # --- выбор ---
    def fmt(self, kind):
        value = self.settings.get("conv_fmt_" + kind)
        return value if value in dict(convert.FORMATS[kind]) else DEFAULTS[kind]

    def option(self, key):
        return self.rows[key][1].key()

    def set_tab(self, kind):
        if kind != self.tab:
            self.tab = kind
            self.refresh()

    def set_format(self, fmt):
        if self.tab == "img" and fmt == "PDF" and self.fmt("img") != "PDF":
            self.before_pdf = self.fmt("img")
        self.save("conv_fmt_" + self.tab, fmt)
        self.refresh()

    def visible_rows(self):
        fmt = self.fmt(self.tab)
        if self.tab == "img":
            if fmt == "PDF":
                sheet = self.option("pdf_page") != "photo"
                return ["pdf_page", "pdf_margin", *(["pdf_turn"] if sheet else []), "pdf_name"]
            rows = ["img_quality"] if fmt in ("JPG", "WEBP", "AVIF") else []
            return rows + (["img_size"] if fmt != "ICO" else [])
        if self.tab == "vid":
            if fmt == "GIF":
                return ["gif_range", "gif_width", "gif_fps"]
            return ["vid_bitrate"] if fmt == "MP3" else ["vid_quality", "vid_size"]
        rows = [] if fmt in ("WAV", "FLAC") else ["aud_bitrate"]
        return rows + ([] if fmt == "OPUS" else ["aud_rate"])

    # --- «Световой стол» ---
    def set_table(self, on):
        if on == self.table_on:
            return
        self.table_on = on
        for item in (self.list, self.add_btn, self.tiles, self.tabs, self.clear_btn, self.dest_btn):
            item.setVisible(not on)
        for item in (self.dest, self.dest_label):
            item.setVisible(on)
        for item in (self.table, self.weigh, self.back_btn, self.restore_btn, self.wipe_btn):
            item.setVisible(on)
        self.dest.buttons[0].setText("Рядом" if on else "Рядом с оригиналом")
        if on:
            self.table.enter()

    def leave_table(self):
        self.set_format(self.before_pdf or DEFAULTS["img"])

    def show_others(self):
        others = [i.kind for i in self.list.items if i.kind != "img"]
        if others:
            self.set_tab(others[0])

    def restore_pages(self):
        """Порядок, повороты и убранные страницы: как было при добавлении."""
        if self.state != "setup":
            return
        for item in self.backup:
            item.turn = 0
        self.list.items[:] = sorted(self.backup, key=lambda i: i.id)
        self.list.current = self.table.current = -1
        self.list.wake()
        self.refresh()

    def on_weighed(self, number, shrink, size):
        for item in self.list.items:
            if item.id == number:
                self.refresh_weight()
                return

    def refresh_weight(self):
        photos = self.good("img")
        mode = self.weigh.mode()
        sizes = [self.weigher.get(i, mode) for i in photos]
        whole = [self.weigher.get(i, "orig") for i in photos]
        self.weigh.show_total(len(photos), None if None in sizes else sum(sizes),
                              None if None in whole else sum(whole))

    def good(self, kind=None):
        return [i for i in self.list.items if not i.bad and (kind is None or i.kind == kind)]

    def refresh(self):
        if not hasattr(self, "go"):
            return
        items = self.list.items
        if not items:
            self.backup = []
        kinds = [k for k in convert.KINDS if any(i.kind == k for i in items)]
        if kinds and self.tab not in kinds:
            self.tab = kinds[0]
        self.title.setText(files(len(items)))
        self.tabs.titles = {k: f"{TABS[k]} · {sum(i.kind == k for i in items)}" for k in kinds}
        self.tabs.show_items(kinds, self.tab)
        self.tiles.notes, self.tiles.kind = dict(convert.FORMATS[self.tab]), self.tab
        self.tiles.show_items([f for f, _ in convert.FORMATS[self.tab]], self.fmt(self.tab))
        self.set_table(self.tab == "img" and self.fmt("img") == "PDF" and bool(self.good("img")))
        shown = self.visible_rows()
        for key, (caption, control) in self.rows.items():
            strip = key in self.strips and not self.table_on
            caption.setVisible(key in shown and not strip and self.table_on)
            control.setVisible(key in shown and not strip and (self.table_on or key == "gif_range"))
        for key, strip in self.strips.items():
            strip.setVisible(key in shown and not self.table_on)
        videos = self.good("vid")
        if videos:
            self.range.set_length(max(i.duration for i in videos) or 10.0)
        pdf = self.fmt("img") == "PDF"
        photos = self.good("img")
        for item in self.sorts:
            item.setVisible(pdf and len(photos) > 1 and (self.table_on or self.tab != "img"))
        if not self.custom_name and photos:
            self.name.setText(pdfmaker.clean_name(os.path.splitext(photos[0].name)[0]))
        good = self.good()
        codes = list(dict.fromkeys(self.fmt(k) for k in kinds))
        self.sum.setText(" · ".join(codes))
        only_pdf = pdf and good and len(photos) == len(good)
        if only_pdf:
            pages = sum(i.pages for i in photos)
            self.go.setText(f"Собрать PDF · {plural(pages, 'страница', 'страницы', 'страниц')}")
        elif len(codes) == 1 and good:
            self.go.setText(f"{files(len(good))} в {codes[0]}")
        else:
            self.go.setText(f"Превратить {files(len(good))}")
        others = len(good) - len(photos)
        self.others_btn.setVisible(self.table_on and others > 0)
        if self.table_on:
            pages = sum(i.pages for i in photos)
            self.title.setText(f"Новый PDF · {pages} стр.")
            self.go.setText(f"Собрать PDF · {pages} стр." if not others
                            else f"PDF + ещё {files(others)}")
            self.others_btn.setText(f"Видео и звук · {others}")
            self.refresh_weight()
            self.table.wake()
        self.go.setEnabled(bool(good))
        self.dest.setToolTip(self.folder_for(good[0].path) if good else "")
        if self.width() > 200:
            self.resizeEvent()
        if not items and self.state == "setup" and self.isVisible() and not self.dust.busy():
            self.emptied.emit()
        self.list.update()

    # --- файлы ---
    def add(self, paths):
        """Берёт фото, видео и звук; возвращает, сколько файлов не подошло."""
        if self.state == "work":
            return 0
        if self.state == "done":  # новая партия начинается с чистого листа
            self.clear()
        self.dust.stop()
        known = {os.path.normcase(i.path) for i in self.list.items}
        found, skipped = [], 0
        for path in paths:
            if os.path.isdir(path):  # бросили папку: берём подходящее из неё по порядку
                try:
                    inside = sorted(os.listdir(path), key=natural)
                except OSError:
                    inside = []
                paths_in = [os.path.join(path, n) for n in inside if not n.startswith(".")]
                batch = [(f, convert.kind_of(f)) for f in paths_in if os.path.isfile(f)]
                batch = [(f, k) for f, k in batch if k]
            else:
                batch = [(path, convert.kind_of(path))]
            for file, kind in batch:
                if not (kind and os.path.isfile(file)):
                    skipped += 1
                elif os.path.normcase(file) not in known:
                    known.add(os.path.normcase(file))
                    found.append(Item(file, kind))
        for delay, item in enumerate(found[:14]):
            item.born += delay * .045  # строки въезжают лесенкой
        if found and not self.list.items:
            self.tab = found[0].kind
        self.list.items += found
        paths = {os.path.normcase(i.path) for i in found}  # заново добавленные не двоятся
        self.backup = [i for i in self.backup if os.path.normcase(i.path) not in paths] + found
        self.refresh()
        if found:
            self.reader.add(found)
        self.say("" if not skipped else f"Это не фото, не видео и не звук. Пропустил: {skipped}")
        self.list.wake()
        return skipped

    def browse(self):
        every = (*pdfmaker.TYPES, *convert.VIDEO_TYPES, *convert.AUDIO_TYPES)
        mask = " ".join("*" + ext for ext in every)
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что превращаем", "",
                                                f"Фото, видео и звук ({mask})")
        if paths:
            self.add(paths)
            self.window().show_sections()  # без этого экран оставался пустым

    def pieces(self):
        """Экран по кускам для «Обвала»: строки или плитки, потом большие карточки."""
        def piece(item, delay=0.0, spin=0.0, falls=True):
            rect = item.geometry()
            return farewell.Piece(farewell.snapshot(item, item.rect()), rect, delay, spin, falls)

        found, loose = [], []
        if self.table_on:
            grid, side = (r.toRect() for r in self.table_rects())
            found.append(farewell.Piece(None, grid, .24, -.22, card=26))
            for item in self.table.pages():
                if item.tx is None:
                    continue
                rect = QRect(round(item.tx) - 62, round(item.ty - self.table.scroll) - 66, 124, 132)
                if rect.intersects(self.table.rect()):
                    place = rect.translated(self.table.pos())
                    loose.append((farewell.snapshot(self.table, rect), place, item.id))
            panel = side
            flat = [self.back_btn, self.title, self.restore_btn, self.wipe_btn, *self.sorts,
                    self.others_btn]
        else:
            for item in self.list.items:
                if item.y is None:
                    continue
                rect = QRect(round(item.y - self.list.scroll), 0, round(self.list.card_width()), ROW)
                if rect.intersects(self.list.rect()):
                    image = farewell.snapshot(self.list, rect)
                    loose.append((image, rect.translated(self.list.pos()), item.id))
            panel = self.tiles.geometry()
            flat = [self.title, self.clear_btn, self.dest_btn, *self.sorts, self.add_btn,
                    self.tabs, self.go, *self.strips.values()]
        found += [piece(w, falls=False) for w in flat if w.isVisible()]
        card = farewell.snapshot(self, panel, True, 26)
        found.append(farewell.Piece(card, panel, .22, .28))
        for number, (image, rect, seed) in enumerate(reversed(loose[:14])):  # нижние первыми
            spin = (farewell.noise(seed + 3) - .5) * 2.4
            found.append(farewell.Piece(image, rect, .02 + min(number, 9) * .04, spin))
        return found

    def clear(self):
        if self.state == "work":
            return
        showy = self.state == "setup" and self.isVisible() and bool(self.list.items)
        pieces = self.pieces() if showy else []
        self.dust.stop()
        self.list.items.clear()
        self.backup = []
        self.table.reset()
        self.weigh.reset()
        self.list.scroll = 0.0
        self.custom_name = False
        self.set_state("setup")
        self.say("")
        self.refresh()
        self.emptied.emit()
        if pieces:
            self.collapse = farewell.Collapse(self.window(), pieces)

    def on_read(self, number, result):
        for item in self.list.items:
            if item.id != number:
                continue
            if isinstance(result, str):
                item.bad = result
            else:
                if "pixels" in result:
                    data, w, h = result["pixels"]
                    item.thumb = QImage(data, w, h, w * 4, QImage.Format_RGBA8888).copy()
                elif result.get("png"):
                    image = QImage.fromData(result["png"])
                    item.thumb = None if image.isNull() else image
                if "sheet" in result:
                    data, w, h = result["sheet"]
                    item.sheet = QImage(data, w, h, w * 4, QImage.Format_RGBA8888).copy()
                    item.dims = result["dims"]
                item.pages = result.get("pages", 1)
                item.duration = result.get("duration", 0.0)
                item.meta = f"{result['note']} · {weight(item.size)}"
                if item.pages > 1:
                    item.meta = f"{plural(item.pages, 'страница', 'страницы', 'страниц')} · {weight(item.size)}"
            self.refresh()
            self.list.wake()
            return

    def say(self, text):
        self.note.setText(text)
        self.note.setToolTip(text)

    def folder_for(self, source):
        if self.dest.key() == "own" and self.settings.get("conv_folder"):
            return self.settings["conv_folder"]
        return os.path.dirname(os.path.abspath(source))

    def pick_destination(self, key):
        if key == "own":
            start = self.settings.get("conv_folder") or self.settings.get("folder", "")
            path = QFileDialog.getExistingDirectory(self.window(), "Куда сохранять", start)
            if path:
                self.save("conv_folder", path)
            elif not self.settings.get("conv_folder"):
                self.dest.select("near")
                return
        self.save("conv_dest", key)
        self.refresh()

    # --- работа ---
    def options_for(self, kind, fmt):
        if fmt == "PDF":
            page = self.option("pdf_page")
            return dict(page=page, margin=self.option("pdf_margin"),
                        turn=self.option("pdf_turn") if page != "photo" else "auto")
        if kind == "img":
            return dict(quality=self.option("img_quality"), size=self.option("img_size"))
        if kind == "aud":
            return dict(bitrate=self.option("aud_bitrate"), rate=self.option("aud_rate"))
        if fmt == "GIF":
            return dict(start=self.range.a, end=self.range.b, width=self.option("gif_width"),
                        fps=self.option("gif_fps"))
        return dict(quality=self.option("vid_quality"), size=self.option("vid_size"),
                    bitrate=self.option("vid_bitrate"))

    def plan(self):
        """Задачи в порядке списка и их карточки для «Мозаики»."""
        jobs, units, bundled = [], [], False
        def size_of(paths):
            return sum(os.path.getsize(x) for x in paths if os.path.isfile(x))

        for item in self.good():
            fmt = self.fmt(item.kind)
            note = dict(convert.FORMATS[item.kind])[fmt]
            stem = os.path.splitext(item.name)[0]
            if fmt == "PDF":
                if bundled:
                    continue
                bundled = True
                photos = self.good("img")
                name = pdfmaker.clean_name(self.name.text() or stem)
                options = dict(self.options_for("img", fmt), turns=[i.turn for i in photos],
                               shrink=self.weigh.mode())
                jobs.append(convert.Job([i.path for i in photos], "img", "PDF",
                                        self.folder_for(item.path), name, options))
                many = len(photos) > 1
                units.append(Unit("img", "ФОТО" if many else item.ext,
                                  f"{len(photos)} фото" if many else item.name, "PDF",
                                  name + ".pdf", "один документ", len(photos),
                                  size_of([i.path for i in photos])))
            else:
                jobs.append(convert.Job([item.path], item.kind, fmt, self.folder_for(item.path),
                                        "", self.options_for(item.kind, fmt)))
                units.append(Unit(item.kind, item.ext, item.name, fmt,
                                  f"{stem}.{fmt.lower()}", note, 1, size_of([item.path])))
        return jobs, units

    def set_state(self, state):
        self.state = state
        if state == "setup":
            self.stage.reset()
            self.stage.hide()
        else:
            self.stage.raise_()
        self.list.locked = state != "setup"
        self.table.locked = state != "setup"
        self.busy.emit()
        self.list.wake()

    def start(self):
        if self.state != "setup" or not self.good():
            return
        jobs, units = self.plan()
        self.job += 1
        run, stop = self.job, threading.Event()
        self.stop_event = stop
        self.say("")
        own = self.dest.key() == "own"
        found = {item.path: item for item in self.list.items}
        self.stage.start(units, "Сохранил в выбранную папку" if own else "Сохранил рядом с оригиналами",
                         [found.get(task.sources[0] if task.sources else "") for task in jobs])
        self.set_state("work")

        def work():
            def send(index, what, value=None):
                try:
                    self.report.emit(run, index, what, value)
                    return True
                except RuntimeError:  # окно уже закрыто
                    return False

            try:
                for index, task in enumerate(jobs):
                    if stop.is_set():
                        raise pdfmaker.Cancelled()
                    send(index, "start")
                    seen = [0.0]

                    def progress(value, index=index):
                        if value - seen[0] >= .005 or value >= 1:
                            seen[0] = value
                            send(index, "progress", value)

                    send(index, "result", convert.convert(task, progress, stop.is_set))
                send(-1, "end")
            except pdfmaker.Cancelled:
                send(-1, "cancelled")

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def on_report(self, run, index, what, value):
        if run != self.job or self.state != "work":
            return
        units = self.stage.units
        if what == "start":
            units[index].state = "run"
        elif what == "progress":
            units[index].progress = value
        elif what == "result":
            unit = units[index]
            unit.seconds, unit.error = value.seconds, value.error
            unit.outputs, unit.lost = value.outputs, len(value.skipped)
            unit.state = "fail" if value.error else "done"
            stats.track("convert.fail" if value.error else "convert." + stats.kind_of(
                value.outputs))
            unit.new_size = sum(os.path.getsize(x) for x in value.outputs if os.path.isfile(x))
            if value.outputs:
                unit.new_name = os.path.basename(value.outputs[0])
        elif what == "end":
            self.state = "done"  # «Мозаика» доигрывает и показывает итог сама
            self.stage.work_done()
        else:
            ready = sum(len(u.outputs) for u in units)
            self.set_state("setup")
            self.say(f"Отменил. Готовые файлы остались: {ready}" if ready else
                     "Отменил. Недоделанный файл удалён")

    def cancel(self):
        if self.state == "work" and self.stop_event:
            self.stop_event.set()
            self.stage.cancel_btn.setEnabled(False)

    def shutdown(self):
        """Окно закрывают: прерываем работу и ждём, пока уберутся черновики."""
        if self.stop_event:
            self.stop_event.set()
        if self.worker:
            self.worker.join(4)
        self.stage.timer.stop()
        self.table.timer.stop()
        self.dust.stop()
        self.weigher.close()

    # --- итог ---
    def outputs(self):
        return [path for unit in self.stage.units for path in unit.outputs]

    def reveal(self, path, action):
        if path and os.path.exists(path):
            action(path)
        else:
            self.stage.where = "Файл перемещён или удалён"
            self.stage.update()

    def show_result(self):
        ready = self.outputs()
        self.reveal(ready[0] if ready else "", lambda p: self.window().reveal_path(Path(p)))

    def open_unit(self, unit):
        self.reveal(unit.outputs[0] if unit.outputs else "", self.window().open_path)

    def pack_result(self):
        found = [p for p in self.outputs() if p.lower().endswith(".pdf")]
        self.reveal(found[0] if found else "", self.compress.emit)
