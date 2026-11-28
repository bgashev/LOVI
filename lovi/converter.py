"""Конвертер «Мост»: файлы слева, формат и настройки справа.

Фото, видео и звук живут в своих вкладках. Фото можно собрать в один PDF в порядке
списка. Ход работы и отчёт показывает «Мозаика»."""
import os
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen)
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from . import convert, pdfmaker
from .parts import font
from .sand import COLORS, KIND_NAMES, Stage, Unit
from .smart import halt
from .widgets import T, WINDOW, Segmented, animate, button, label, window_shape

TOP, BOTTOM, SIDE = 52, 78, 24
ROW, GAP = 54, 6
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
        return dict(pixels=(data, w, h), note=f"{width}×{height}", pages=pages)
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
        self.press, self.drag, self.drag_y, self.grab_dy = None, None, 0.0, 0.0
        self.locked = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Файлы по порядку")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    # --- состав и порядок ---
    def wake(self):
        if not self.timer.isActive():
            self.timer.start(16)
        self.update()

    def top(self, index):
        return index * (ROW + GAP)

    def room(self):
        return max(len(self.items) * (ROW + GAP) - GAP - self.height(), 0)

    def scroll_to(self, value):
        self.scroll = min(max(value, 0.0), float(self.room()))
        self.update()

    def reveal(self, index):
        if self.top(index) < self.scroll:
            self.scroll_to(self.top(index))
        elif self.top(index) + ROW > self.scroll + self.height():
            self.scroll_to(self.top(index) + ROW - self.height())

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
        del self.items[index]
        self.current = min(self.current, len(self.items) - 1)
        self.over = -1
        self.scroll_to(self.scroll)
        self.wake()
        self.changed.emit()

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
            edge = 34
            if self.drag_y < edge:
                self.scroll_to(self.scroll - (edge - self.drag_y) / 3)
                self.follow()
            elif self.drag_y > self.height() - edge:
                self.scroll_to(self.scroll + (self.drag_y - self.height() + edge) / 3)
                self.follow()
            moving = True
        now = time.monotonic()
        for index, item in enumerate(self.items):
            goal = self.top(index)
            if item is self.drag:
                item.y = self.drag_y - self.grab_dy + self.scroll
            elif item.y is None:
                item.y = goal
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
    def index_at(self, y):
        place = y + self.scroll
        index = int(place // (ROW + GAP))
        return index if 0 <= index < len(self.items) and place - self.top(index) <= ROW else -1

    def cross(self, index):
        return QRectF(self.width() - 44, self.top(index) - self.scroll + 11, 32, 32)

    def follow(self):
        """Перетаскиваемая строка занимает место, над которым она сейчас."""
        middle = self.drag_y - self.grab_dy + self.scroll + ROW / 2
        old = self.items.index(self.drag)
        new = min(max(int(middle // (ROW + GAP)), 0), len(self.items) - 1)
        if new != old:
            self.items.insert(new, self.items.pop(old))
            self.current = new
            self.changed.emit()

    def mousePressEvent(self, event):
        index = self.index_at(event.position().y())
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
        y = event.position().y()
        self.over = self.index_at(y)
        if self.drag is None and self.press and (event.position() - self.press[0]).manhattanLength() > 6:
            self.drag = self.press[1]
            row = self.items.index(self.drag)
            self.grab_dy = self.press[0].y() - (self.top(row) - self.scroll)
            self.setCursor(Qt.ClosedHandCursor)
        if self.drag is not None:
            self.drag_y = y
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
        self.scroll_to(self.scroll - event.angleDelta().y() / 2)
        if self.drag is not None:
            self.follow()

    def keyPressEvent(self, event):
        key, ctrl = event.key(), event.modifiers() & Qt.ControlModifier
        if key in (Qt.Key_Up, Qt.Key_Down) and self.items:
            step = -1 if key == Qt.Key_Up else 1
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
        for item in order:
            index = self.items.index(item)
            y = (self.top(index) if item.y is None else item.y) - self.scroll
            if y > self.height() or y + ROW < 0:
                continue
            age = min(max(time.monotonic() - item.born, 0) / .4, 1.0)
            eased = 1 - (1 - age) ** 3
            p.save()
            p.setOpacity(eased)
            lifted = item is self.drag
            numbered = item.kind == "img" and self.owner.fmt("img") == "PDF"
            chosen = item.kind == self.owner.tab
            slide = 5 if chosen else 0
            rect = QRectF(1.5 + slide + (1 - eased) * -26, y + .75, self.width() - 15, ROW - 1.5)
            if lifted:
                p.setPen(Qt.NoPen)
                for spread in (6, 4, 2):
                    p.setBrush(QColor(0, 0, 0, 12))
                    p.drawRoundedRect(rect.adjusted(-spread / 2, spread / 2, spread / 2, spread), 16, 16)
            outline = QColor(T["ac"])
            if not (lifted or (index == self.current and self.hasFocus())):
                outline.setAlphaF(.55)
            p.setPen(QPen(outline, 1.5) if chosen or lifted else Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(rect, 17, 17)
            left = rect.left() + 8
            if numbered:  # номер страницы будущего PDF
                badge = QRectF(left, rect.center().y() - 11, 24, 22)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft" if item.bad else "ac"]))
                p.drawRoundedRect(badge, 11, 11)
                p.setPen(QColor(T["bad" if item.bad else "on"]))
                p.setFont(font(10 if number[item.id] > 99 else 11))
                p.drawText(badge, Qt.AlignCenter, "!" if item.bad else str(number[item.id]))
                left += 32
            art = QRectF(left, rect.center().y() - 20, 40, 40)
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
            text_left = art.right() + 9
            show_badge = not numbered and not item.bad
            room = rect.right() - text_left - (64 if show_badge else 30)
            p.setFont(font(12))
            p.setPen(QColor(T["fg"]))
            name = QFontMetricsF(p.font()).elidedText(item.name, Qt.ElideMiddle, room)
            p.drawText(QRectF(text_left, rect.top() + 8, room, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.setFont(font(11, False))
            p.setPen(QColor(T["bad" if item.bad else "mu"]))
            wide = rect.right() - text_left - 28
            meta = QFontMetricsF(p.font()).elidedText(item.bad or item.meta, Qt.ElideRight,
                                                      wide if not show_badge else room)
            p.drawText(QRectF(text_left, rect.top() + 26, wide, 18), Qt.AlignLeft | Qt.AlignVCenter, meta)
            end = rect.right() - 17
            show_cross = index == self.over and self.drag is None and not self.locked
            if show_cross:
                p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
                middle = QPointF(self.cross(index).center())
                for a, b in (((-4, -4), (4, 4)), ((4, -4), (-4, 4))):
                    p.drawLine(middle + QPointF(*a), middle + QPointF(*b))
            elif numbered and not self.locked:  # ручка «потяни меня»
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac" if lifted else "line"]))
                for dx in (-3, 3):
                    for dy in (-6, 0, 6):
                        p.drawEllipse(QPointF(end + dx, rect.center().y() + dy), 1.7, 1.7)
            if show_badge and not show_cross and not numbered:
                code = "→ " + self.owner.fmt(item.kind)
                p.setFont(font(10))
                width = QFontMetricsF(p.font()).horizontalAdvance(code) + 14
                tag = QRectF(rect.right() - width - 9, rect.center().y() - 10, width, 20)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(tag, 10, 10)
                p.setPen(QColor(T["on"]))
                p.drawText(tag, Qt.AlignCenter, code)
            p.restore()
        if self.room():
            total = self.room() + self.height()
            high = max(self.height() * self.height() / total, 30)
            at = (self.height() - high) * self.scroll / self.room()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(self.width() - 5, at, 4, high), 2, 2)


class Choice(Segmented):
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
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
        p.setBrush(QColor(T["fg"]))
        lens = self.current()
        p.drawRoundedRect(lens, lens.height() / 2, lens.height() / 2)
        p.setFont(font(12))
        for i, key in enumerate(self.keys):
            rect = self.rect_of(i)
            inside = lens.contains(rect.center())
            p.setPen(QColor(T["bg" if inside else "fg" if i == self.over else "mu"]))
            p.drawText(rect, Qt.AlignCenter, self.titles.get(key, key))


class Tiles(Slider):
    columns = 2

    def __init__(self, parent):
        super().__init__(parent)
        self.notes, self.tile = {}, 44

    def rect_of(self, i):
        width = (self.width() - 8) / 2
        return QRectF((i % 2) * (width + 8), (i // 2) * (self.tile + 6), width, self.tile)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        lens, radius = self.current(), min(self.tile / 2.4, 17)
        p.setPen(Qt.NoPen)
        for i in range(len(self.keys)):
            p.setBrush(QColor(T["soft" if i == self.over else "bg"]))
            p.drawRoundedRect(self.rect_of(i), radius, radius)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(lens, radius, radius)
        for i, key in enumerate(self.keys):
            rect = self.rect_of(i)
            inside = lens.contains(rect.center())
            p.setFont(font(14))
            p.setPen(QColor(T["on" if inside else "fg"]))
            p.drawText(rect.adjusted(14, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, key)
            p.setFont(font(11, False))
            ink = QColor(T["on" if inside else "mu"])
            p.setPen(ink)
            room = rect.adjusted(68, 0, -8, 0)
            note = QFontMetricsF(p.font()).elidedText(self.notes.get(key, ""), Qt.ElideRight, room.width())
            p.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, note)


class Range(QWidget):
    """Кусок ролика для GIF: две ручки и подпись."""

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
        return 9 + (self.track() - 18) * value / self.length

    def value(self, x):
        return min(max((x - 9) / (self.track() - 18) * self.length, 0.0), self.length)

    def move_end(self, end, value):
        least = min(.5, self.length)
        if end == "a":
            self.a = min(max(value, 0.0), self.b - least)
        else:
            self.b = max(min(value, self.length), self.a + least)
        self.update()

    def mousePressEvent(self, event):
        value = self.value(event.position().x())
        self.grab_end = "a" if abs(value - self.a) < abs(value - self.b) else "b"
        self.move_end(self.grab_end, value)

    def mouseMoveEvent(self, event):
        if self.grab_end:
            self.move_end(self.grab_end, self.value(event.position().x()))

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
        p.setRenderHint(QPainter.Antialiasing)
        middle = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(0, middle - 2, self.track(), 4), 2, 2)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(self.x(self.a), middle - 2, self.x(self.b) - self.x(self.a), 4))
        for value in (self.a, self.b):
            p.drawEllipse(QPointF(self.x(value), middle), 8, 8)
        p.setFont(font(11))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(self.track() + 8, 0, 112, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{clock(self.a)} – {clock(self.b)} · {self.b - self.a:.0f} с")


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
        self.report.connect(self.on_report)
        self.build()
        self.refresh()
        self.hide()

    # --- сборка экрана ---
    def build(self):
        self.title = label("", "head")
        self.title.setParent(self)
        self.clear_btn = button("Очистить", "main", self.clear)
        self.clear_btn.setParent(self)
        self.sorts = []
        for key, text in (("name", "По имени"), ("date", "По дате"), ("flip", "Наоборот")):
            item = button(text, "chip", lambda key=key: self.list.sort(key))
            item.setParent(self)
            self.sorts.append(item)
        self.list = PageList(self)
        self.list.changed.connect(self.refresh)
        self.list.picked.connect(lambda item: self.set_tab(item.kind))
        self.add_btn = button("+ Добавить файлы", "soft", self.browse)
        self.add_btn.setParent(self)

        self.tabs = Tabs(self)
        self.tabs.chosen.connect(self.set_tab)
        self.tiles = Tiles(self)
        self.tiles.chosen.connect(self.set_format)
        self.rows = {}
        for key, (text, options, default) in OPTIONS.items():
            caption = label(text, "muted")
            caption.setParent(self)
            value = self.settings.get("conv_" + key)
            control = Choice(options, value if value in dict(options) else default, 70, 30, True)
            control.setParent(self)
            control.changed.connect(lambda v, key=key: (self.save("conv_" + key, v), self.refresh()))
            self.rows[key] = (caption, control)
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
        self.go = button("", "go", self.start)
        self.go.setParent(self)

        self.stage = Stage(self)
        self.stage.cancel_btn.clicked.connect(self.cancel)
        self.stage.open_btn.clicked.connect(self.show_result)
        self.stage.pack_btn.clicked.connect(self.pack_result)
        self.stage.again_btn.clicked.connect(self.clear)
        self.stage.on_open = self.open_unit

    def panel(self):
        left = min(max(int(self.width() * .32), 262), 310)
        return QRectF(SIDE + left + 14, TOP, self.width() - 2 * SIDE - left - 14,
                      self.height() - TOP - BOTTOM)

    def resizeEvent(self, _=None):
        self.stage.setGeometry(self.rect())
        panel = self.panel().toRect()
        left = panel.left() - 14 - SIDE
        bottom = panel.bottom() + 1
        self.title.setGeometry(SIDE, TOP, left - 100, 30)
        self.clear_btn.setGeometry(SIDE + left - 96, TOP, 96, 30)
        ordering = not self.sorts[0].isHidden()
        x = SIDE
        for item in self.sorts:
            width = item.sizeHint().width()
            item.setGeometry(x, TOP + 34, width, 28)
            x += width + 6
        top = TOP + (70 if ordering else 38)
        self.list.setGeometry(SIDE, top, left, bottom - top - 48)
        self.add_btn.setGeometry(SIDE, bottom - 40, left, 40)

        inner = panel.adjusted(16, 12, -16, -12)
        x, w = inner.left(), inner.width()
        self.tabs.setGeometry(x, inner.top(), w, 38)
        top = inner.top() + 46
        foot = inner.bottom() + 1 - 44
        dest_y = foot - 52
        rows = [k for k, (c, _) in self.rows.items() if not c.isHidden()]
        lines = (len(self.tiles.keys) + 1) // 2 or 1
        free = dest_y - top - len(rows) * 36 - 10
        self.tiles.tile = int(min(max((free - 6 * (lines - 1)) / lines, 30), 46))
        high = lines * (self.tiles.tile + 6) - 6
        self.tiles.setGeometry(x, top, w, high)
        y = top + high + 10
        for key in rows:
            caption, control = self.rows[key]
            caption.setGeometry(x + 4, y, 76, 30)
            if isinstance(control, Choice):
                control.set_cell(min(96, (w - 82) // len(control.buttons)))
                control.move(x + 82, y)
            else:
                control.setGeometry(x + 82, y, min(w - 82, 384), 30)
            y += 36
        self.dest_label.setGeometry(x + 4, dest_y, 76, 30)
        self.dest.set_cell(min(150, (w - 82) // 2))
        self.dest.move(x + 82, dest_y)
        self.note.setGeometry(x + 4, foot - 19, w - 8, 17)
        self.sum_title.setGeometry(x + 4, foot + 3, 132, 17)
        self.sum.setGeometry(x + 4, foot + 21, 132, 19)
        self.go.setGeometry(x + 144, foot, w - 144, 44)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect(), 0 if self.window().isMaximized() else WINDOW["radius"]),
                   QColor(T["bg"]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.panel(), 26, 26)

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

    def good(self, kind=None):
        return [i for i in self.list.items if not i.bad and (kind is None or i.kind == kind)]

    def refresh(self):
        if not hasattr(self, "go"):
            return
        items = self.list.items
        kinds = [k for k in convert.KINDS if any(i.kind == k for i in items)]
        if kinds and self.tab not in kinds:
            self.tab = kinds[0]
        self.title.setText(files(len(items)))
        self.tabs.titles = {k: f"{TABS[k]} · {sum(i.kind == k for i in items)}" for k in kinds}
        self.tabs.show_items(kinds, self.tab)
        self.tiles.notes = dict(convert.FORMATS[self.tab])
        self.tiles.show_items([f for f, _ in convert.FORMATS[self.tab]], self.fmt(self.tab))
        shown = self.visible_rows()
        for key, (caption, control) in self.rows.items():
            caption.setVisible(key in shown)
            control.setVisible(key in shown)
        videos = self.good("vid")
        if videos:
            self.range.set_length(max(i.duration for i in videos) or 10.0)
        pdf = self.fmt("img") == "PDF"
        photos = self.good("img")
        for item in self.sorts:
            item.setVisible(pdf and len(photos) > 1)
        if not self.custom_name and photos:
            self.name.setText(pdfmaker.clean_name(os.path.splitext(photos[0].name)[0]))
        good = self.good()
        codes = list(dict.fromkeys(self.fmt(k) for k in kinds))
        self.sum.setText(" · ".join(codes))
        only_pdf = pdf and good and len(photos) == len(good)
        if only_pdf:
            pages = sum(i.pages for i in photos)
            self.go.setText(f"Собрать PDF · {plural(pages, 'страница', 'страницы', 'страниц')}")
        else:
            self.go.setText(f"Превратить {files(len(good))}")
        self.go.setEnabled(bool(good))
        self.dest.setToolTip(self.folder_for(good[0].path) if good else "")
        if self.width() > 200:
            self.resizeEvent()
        if not items and self.state == "setup" and self.isVisible():
            self.emptied.emit()
        self.list.update()

    # --- файлы ---
    def add(self, paths):
        """Берёт фото, видео и звук; возвращает, сколько файлов не подошло."""
        if self.state == "work":
            return 0
        if self.state == "done":  # новая партия начинается с чистого листа
            self.clear()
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

    def clear(self):
        if self.state == "work":
            return
        self.list.items.clear()
        self.list.scroll = 0.0
        self.custom_name = False
        self.set_state("setup")
        self.say("")
        self.refresh()
        self.emptied.emit()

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
                jobs.append(convert.Job([i.path for i in photos], "img", "PDF",
                                        self.folder_for(item.path), name, self.options_for("img", fmt)))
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
        self.stage.start(units, "Сохранил в выбранную папку" if own else "Сохранил рядом с оригиналами")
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
