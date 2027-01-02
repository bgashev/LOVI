"""Cut: монтаж внутри LOVI. Один проект и три режима на выбор: Стол, Лента и Рилс."""
import math
import copy
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import replace

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainterPath, QPen, QGuiApplication
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from .. import convert, haze, pdfmaker, stats, toolwork, voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..smart import halt
from ..soundlab import rec
from ..studio import TOP, FullPage, face, text
from ..toolbox import Work
from ..toolparts import painter
from ..voiceparts import cool, header, place_header
from ..widgets import T, animate, reduced_motion
from .exportpill import ExportPill
from . import captions, colour, export, extra, fx, glyphs, matte, made, media, motion, newproject, ramp, shelfstore, studio, titles, vocab, zones
from .bin import Bin
from .keys import letter
from .capsview import Captions
from .exportview import Export, sized
from .export import sample_command
from .rampview import Ramp
from .model import transfer, core, swap, FORMATS, LAYERS, POSE, History, Project, own_key, own_size, sort
from .playback import Engine
from .ribbon import FAST, SLOW, Ribbon, ghost, tall_time
from .side import Grid, Props, Shelf, scenery
from .view import View
from .. import journal
from .theme import Flat, ask_sure, darkened, menu, modal, radius, strict

SIDE, GAP = 22, 10
MODES = (("table", "Стол", "cut:grid"), ("film", "Лента", "cut:film"), ("reel", "Рилс", "cut:phone"))
ABOUT = {"table": "Всё на одном столе", "film": "Крупный кадр", "reel": "Кадр во всю высоту"}
FRAMES = (("9:16", "Вертикальный", "Reels, TikTok, Shorts"), ("16:9", "Широкий", "YouTube, кино"), ("1:1", "Квадрат", "Лента и карусели"), ("led", "LED-экран", "Экраны в городе"))
SIZES = {"table": {"l": 250, "r": 262, "h": 232}, "film": {"l": 270, "r": 262, "h": 184}, "reel": {"l": 250, "r": 262, "h": 220}}
LIMITS = {"l": (190, 420), "r": (210, 420), "h": (150, 420)}
FILES = (*convert.VIDEO_TYPES, *convert.AUDIO_TYPES, *pdfmaker.TYPES)


class Signals(QObject):
    imported = Signal(object, object, str)
    art = Signal(str, object, object)
    task = Signal(str, float, str)           # ход фонового дела: имя, доля, слова
    done = Signal(str, object, str)          # имя, результат, ошибка


_covers = {}


def sharp_cover(clip):
    """Чёткий кадр начала проекта. Один файл снимаем один раз за запуск."""
    second = clip.src + min(clip.dur * clip.speed / 3, 2.0) if not clip.still else 0.0
    key = clip.path, round(second, 1)
    if key not in _covers:
        try:
            if clip.still:
                image = QImage(clip.path)
                if image.width() > media.COVER:
                    image = image.scaledToWidth(media.COVER, Qt.SmoothTransformation)
            else:
                image = QImage.fromData(media.cover(clip.path, second, clip.width, clip.height, clip.hdr) or b"")
        except (OSError, convert.Failed, subprocess.TimeoutExpired):
            image = QImage()
        _covers[key] = image
    return None if _covers[key].isNull() else _covers[key]


def redo_cover(ident, path):
    try:
        first = next((c for c in shelfstore.load(ident)["project"].on("main") if os.path.exists(c.path)), None)
    except (OSError, ValueError):
        return None
    image = sharp_cover(first) if first is not None else None
    if image is not None:
        image.save(path, "JPG", 90)
    return image


class Bar(QWidget):
    """Капсула кнопок-значков. items() каждый раз говорит, какие сейчас кнопки и что из них включено."""
    pressed = Signal(str)

    def __init__(self, page, items, high=38):
        super().__init__(page)
        self.items, self.hot = items, None
        self.setFixedHeight(high)
        self.slim = False               # тесная строка: кнопки-значки чуть уже
        self.bare = False               # без подложки: только сами кнопки
        self.flat = False               # строка у ленты: мелкие значки без капсул, «|» — тонкая черта
        self.setMouseTracking(True)

    def cells(self):
        out, x, size = [], 3.0, QFontMetricsF(face(12.5, 600))
        for key, icon, words, tip, on, live in self.items():
            if self.flat:
                wide = 11 if key == "|" else 26 if self.slim else 30
                out.append((QRectF(x, 2, wide, self.height() - 4), key, icon, "", tip, on, live and key != "|"))
                x += wide
                continue
            wide = (30 if self.slim else 34) if not words else size.horizontalAdvance(words) + 46
            out.append((QRectF(x, 3, wide, self.height() - 6), key, icon, words, tip, on, live))
            x += wide + 2
        return out

    def fit(self):
        cells = self.cells()
        self.setFixedWidth(round(cells[-1][0].right() + 3) if cells else 0)
        self.update()

    def mouseMoveEvent(self, event):
        found = next((c for c in self.cells() if c[0].contains(event.position())), None)
        hot = found[1] if found and found[6] else None
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip(found[4] if found else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        found = next((c for c in self.cells() if c[0].contains(event.position())), None)
        if found and found[6] and event.button() == Qt.LeftButton:
            self.pressed.emit(found[1])
            self.fit()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        if not self.bare:
            p.drawRoundedRect(QRectF(self.rect()), radius(self.height() / 2), radius(self.height() / 2))
        if self.flat:
            return self.paint_flat(p)
        for box, key, icon, words, _, on, live in self.cells():
            main = key == "play"
            if on or main or self.hot == key:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on or main else blend(T["card"], T["fg"], .08))
                p.drawRoundedRect(box, radius(box.height() / 2), radius(box.height() / 2))
            p.setOpacity(1.0 if live else .4)
            ink = T["on"] if on or main else T["fg"]
            art.sign(p, icon, QRectF(box.left() + 9, box.center().y() - 8, 16, 16), ink, 2)
            if words:
                text(p, box.adjusted(31, 0, -8, 0), words, 12.5, ink, 600, align=LEFT)
            p.setOpacity(1)


    def paint_flat(self, p):
        for box, key, icon, _, _, on, live in self.cells():
            if key == "|":
                p.fillRect(QRectF(box.center().x(), box.center().y() - 7, 1, 14), QColor(T["line"]))
                continue
            if on or self.hot == key:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(T["card"], T["fg"], .14 if on else .08))
                p.drawRoundedRect(box, 5, 5)
            p.setOpacity(1.0 if live else .35)
            art.sign(p, icon, QRectF(box.center().x() - 8, box.center().y() - 8, 16, 16), T["fg"] if on or self.hot == key else blend(T["card"], T["fg"], .72), 1.6)
            p.setOpacity(1)


class Zoom(QWidget):
    """Масштаб ленты: тонкая черта с бегунком между «мельче» и «крупнее»."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.shown = page, 0.0
        self.setFixedSize(84, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Масштаб ленты")
        self.setAccessibleName("Масштаб ленты")

    def share(self):
        return math.log(self.page.ribbon.scale / SLOW) / math.log(FAST / SLOW)

    def pull(self, x):
        share = max(0.0, min(1.0, (x - 7) / max(1, self.width() - 14)))
        self.page.ribbon.zoom(SLOW * (FAST / SLOW) ** share / self.page.ribbon.scale)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pull(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.pull(event.position().x())

    def paintEvent(self, _):
        p = painter(self)
        self.shown = self.page.ribbon.scale
        at, mid = 7 + (self.width() - 14) * max(0.0, min(1.0, self.share())), self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(7, mid - 1, self.width() - 14, 2), 1, 1)
        p.setBrush(blend(T["card"], T["fg"], .55))
        p.drawRoundedRect(QRectF(7, mid - 1, at - 7, 2), 1, 1)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(QPointF(at, mid), 5, 5)


class Views(Bar):
    """Стол, Лента, Рилс: три значка. Выбранный отмечен мягким кружком, который переезжает на новое место."""
    changed = Signal(str)

    def __init__(self, page, current):
        self.current = current
        super().__init__(page, lambda: [(key, icon, "", f"{word}: {ABOUT[key].lower()}", False, True) for key, word, icon in MODES])
        self.setAccessibleName("Вид")
        self.at = float(self.place_of(current))
        self.pressed.connect(self.press)
        self.fit()

    def place_of(self, key):
        return [m[0] for m in MODES].index(key)

    def press(self, key):
        if key != self.current:
            self.select(key)
            self.changed.emit(key)

    def select(self, key):
        if key == self.current:
            return
        self.current = key
        end = float(self.place_of(key))
        if reduced_motion() or not self.isVisible():
            self.move_mark(end)
        else:
            animate(self, self.at, end, 220, self.move_mark)

    def move_mark(self, value):
        self.at = float(value)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), radius(self.height() / 2), radius(self.height() / 2))
        cells = self.cells()
        first = cells[0][0]
        p.setBrush(blend(T["card"], T["fg"], .10))
        p.drawRoundedRect(first.translated(self.at * (first.width() + 2), 0), radius(first.height() / 2), radius(first.height() / 2))
        for box, key, icon, *_ in cells:
            if key == self.hot and key != self.current:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(T["card"], T["fg"], .06))
                p.drawRoundedRect(box, radius(box.height() / 2), radius(box.height() / 2))
            art.sign(p, icon, QRectF(box.center().x() - 8, box.center().y() - 8, 16, 16), T["fg" if key == self.current else "mu"], 2)


class Grip(QWidget):
    """Граница между панелями: потяни, и размер запомнится. Двойной щелчок возвращает обычный."""

    def __init__(self, page, key):
        super().__init__(page)
        self.page, self.key, self.hot, self.start = page, key, False, None
        self.setCursor(Qt.SplitVCursor if key == "h" else Qt.SplitHCursor)
        self.setAccessibleName("Размер панелей")

    def enterEvent(self, _):
        self.hot = True
        self.update()

    def leaveEvent(self, _):
        self.hot = False
        self.update()

    def mousePressEvent(self, event):
        self.start = event.globalPosition(), self.page.sizes[self.page.mode][self.key]

    def mouseMoveEvent(self, event):
        if self.start:
            shift = event.globalPosition() - self.start[0]
            move = {"l": shift.x(), "r": -shift.x(), "h": -shift.y()}[self.key]
            low, high = LIMITS[self.key]
            self.page.sizes[self.page.mode][self.key] = round(max(low, min(high, self.start[1] + move)))
            self.page.lay()

    def mouseReleaseEvent(self, _):
        self.start = None
        self.page.remember()
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.page.sizes[self.page.mode][self.key] = SIZES[self.page.mode][self.key]
        self.page.lay()
        self.page.remember()

    def paintEvent(self, _):
        p, c = painter(self), QRectF(self.rect()).center()
        tone = QColor(T["ac"] if self.hot or self.start else T["mu"])
        tone.setAlphaF(1.0 if self.hot or self.start else .3)
        long = 60 if self.hot or self.start else 34
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        w, h = (long, 3) if self.key == "h" else (3, long)
        p.drawRoundedRect(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), radius(1.5), radius(1.5))


class Start(QWidget):
    """Начало работы: слева новый ролик строками, справа недавние. Пока их нет, одна плашка посередине."""
    born = Signal(str)
    opened = Signal(str)
    dropped = Signal(str)
    asked = Signal()
    ROW, HEAD, PAD = 60, 58, 10

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hot, self.rows, self.shots, self.t, self.anim = page, None, [], {}, 1.0, None
        self.setMouseTracking(True)
        self.setAccessibleName("Новый ролик или недавние")

    def refresh(self):
        self.rows, self.shots = shelfstore.recent(), {}
        halt(self.anim)
        self.t = 1.0
        if not reduced_motion() and self.isVisible():
            self.anim = animate(self, 0.0, 1.0, 420, self.go, QEasingCurve.OutCubic)
        self.update()

    def go(self, value):
        self.t = value
        self.update()

    def panel(self):
        """Плашка «Новый ролик»."""
        tall = self.HEAD + self.ROW * (len(FRAMES) + 2) + 13 + self.PAD
        if self.rows:
            return QRectF(0, 0, min(400.0, self.width() * .38), tall)
        wide = min(520.0, self.width())
        return QRectF((self.width() - wide) / 2, max(0.0, (self.height() - tall) * .42), wide, tall)

    def frames(self):
        """Форматы, а под чертой «Открыть файл»."""
        box, out = self.panel(), {}
        for n, key in enumerate([f"f:{k}" for k, _, _ in FRAMES] + ["s:", "o:"]):
            out[key] = QRectF(box.left() + self.PAD, box.top() + self.HEAD + n * self.ROW + (13 if key == "o:" else 0), box.width() - 2 * self.PAD, self.ROW - 4)
        return out

    def cards(self):
        if not self.rows:
            return {}
        left = self.panel().right() + 28
        room = self.width() - left
        count = max(1, int((room + 12) // 212))
        w = (room - (count - 1) * 12) / count
        shown = self.rows[:count * max(1, int((self.height() - 44) // 158))]
        return {"p:" + row[0]: QRectF(left + n % count * (w + 12), 44 + n // count * 158, w, 146) for n, row in enumerate(shown)}

    def where(self, at):
        for key, box in {**self.frames(), **self.cards()}.items():
            if box.contains(at):
                return key, key[0] == "p" and QRectF(box.right() - 34, box.top() + 8, 26, 26).contains(at)
        return None

    def mouseMoveEvent(self, event):
        hot = self.where(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip("Удалить проект" if hot and hot[1] else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mouseReleaseEvent(self, event):
        found = self.where(event.position())
        if found:
            key, cross = found
            if key == "o:":
                return self.asked.emit()
            if key == "s:":
                return self.born.emit(self.page.box.host.settings.get("cut_custom") or "16:9")
            (self.dropped if cross else self.opened if key[0] == "p" else self.born).emit(key[2:])

    def line(self, p, box, key, icon, name, hint, tail, v):
        """Строка: слева форма кадра в настоящих пропорциях, справа размер, под мышью стрелка."""
        hot = bool(self.hot and self.hot[0] == key)
        p.setOpacity(v)
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(box, radius(16), radius(16))
        spot, ink = QPointF(box.left() + 32, box.center().y()), T["ac"] if hot else T["fg"]
        own = key == "s:"                                          # свой размер выделен: пунктир «задай сам», значок на плашке
        if own:
            pen = QPen(QColor(T["ac" if hot else "mu"]), 1.2)
            pen.setDashPattern([4, 4])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush if hot else blend(T["card"], T["fg"], .04))
            p.drawRoundedRect(box.adjusted(4.5, 2.5, -4.5, -2.5), radius(14), radius(14))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(spot.x() - 17, spot.y() - 17, 34, 34), radius(10), radius(10))
            ink = T["on"]
        if icon:
            art.sign(p, icon, QRectF(spot.x() - 10, spot.y() - 10, 20, 20), ink, 1.9)
        else:
            w, h = FORMATS[key[2:]]
            k = 30 / max(w, h)
            shape = QRectF(0, 0, w * k, h * k)
            shape.moveCenter(spot)
            p.setPen(QPen(QColor(ink), 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(shape, radius(3.5), radius(3.5))
            if key == "f:led":                                 # экран на опоре
                p.drawLine(QPointF(spot.x(), shape.bottom()), QPointF(spot.x(), shape.bottom() + 5))
        x, room = box.left() + 64, box.width() - 64 - (110 if tail else 34)
        text(p, QRectF(x, box.top() + 9, room, 20), name, 14.5, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(x, box.top() + 29, room, 18), hint, 12.5, T["mu"], 500, align=LEFT, elide=True)
        text(p, QRectF(box.right() - 130, box.top(), 92 if hot else 114, box.height()), tail, 12.5, T["fg" if hot else "mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        if own and not hot:
            art.sign(p, "cut:plus", QRectF(box.right() - 30, box.center().y() - 8, 16, 16), T["fg"], 2)
        if hot:
            art.sign(p, "cut:chevron", QRectF(box.right() - 30, box.center().y() - 8, 16, 16), T["ac"], 2.1)
        p.setOpacity(1)

    def paintEvent(self, _):
        p = painter(self)
        box, rows = self.panel(), self.frames()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, radius(26), radius(26))
        text(p, QRectF(box.left() + 24, box.top() + 14, box.width() - 48, 34), "Новый ролик", 18, T["fg"], 800, True, LEFT)
        for n, (key, name, hint) in enumerate(FRAMES):
            w, h = FORMATS[key]
            self.line(p, rows["f:" + key], "f:" + key, "", name, hint, f"{w}×{h}", max(0.0, min(1.0, self.t * 1.8 - n * .16)))
        kept = own_size(self.page.box.host.settings.get("cut_custom"))
        self.line(p, rows["s:"], "s:", "edit", "Свой размер", "Любые ширина и высота", "{}×{}".format(*kept) if kept else "", max(0.0, min(1.0, self.t * 1.8 - .64)))
        last = rows["o:"]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRect(QRectF(last.left() + 12, last.top() - 9, last.width() - 24, 1))
        self.line(p, last, "o:", "cut:folder", "Открыть видео или фото", "Или брось сюда. Формат возьму из файла", "", max(0.0, min(1.0, self.t * 1.8 - .8)))
        cards = self.cards()
        if cards:
            text(p, QRectF(next(iter(cards.values())).left() + 2, 6, 300, 28), "Недавние", 18, T["fg"], 800, True, LEFT)
        for row in self.rows:
            ident, name, when, shot, length, fmt = row
            if "p:" + ident not in cards:
                continue
            box, hot = cards["p:" + ident], self.hot if self.hot and self.hot[0] == "p:" + ident else None
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], T["fg"], .05 if hot else 0))
            p.drawRoundedRect(box, radius(20), radius(20))
            pane = QRectF(box.left() + 6, box.top() + 6, box.width() - 12, 88)
            if ident not in self.shots:
                self.shots[ident] = QImage(shot)
                if self.shots[ident].width() < 320:         # обложка старых проектов из крошечной миниатюры: снимаем заново
                    self.shots[ident] = redo_cover(ident, shot) or self.shots[ident]
            path = QPainterPath()
            path.addRoundedRect(pane, radius(15), radius(15))
            p.save()
            p.setClipPath(path)
            Grid.cover(p, pane, self.shots[ident]) if not self.shots[ident].isNull() else scenery(p, pane, True)
            p.restore()
            text(p, QRectF(box.left() + 14, box.top() + 98, box.width() - 28, 20), name, 13, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(box.left() + 14, box.top() + 118, box.width() - 28, 18), f"{FORMATS[fmt][0]}×{FORMATS[fmt][1]}, {tall_time(length)}, {ago(when)}", 11.5, T["mu"], 500, align=LEFT, elide=True)
            if hot:
                spot = QRectF(box.right() - 34, box.top() + 8, 26, 26)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(20, 18, 17, 235 if hot[1] else 160))
                p.drawEllipse(spot)
                art.sign(p, "cut:bin", spot.adjusted(6.5, 6.5, -6.5, -6.5), "#FFFFFF")


def ago(when):
    days = (time.time() - when) / 86400
    if days < 1 and time.localtime(when).tm_mday == time.localtime().tm_mday:
        return time.strftime("сегодня в %H:%M", time.localtime(when))
    return time.strftime("%d.%m", time.localtime(when))


class CutPage(FullPage):
    ear = None
    copied = None                           # клип, чьи настройки скопированы
    key, title, empty = "editor", "Cut", ""
    want, least = (1240, 820), (980, 680)
    many = True

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        kept = box.host.settings
        self.mode = kept.get("cut_mode") if kept.get("cut_mode") in dict((m[0], 1) for m in MODES) else "table"
        saved = kept.get("cut_sizes") if isinstance(kept.get("cut_sizes"), dict) else {}
        self.sizes = {m: {k: max(LIMITS[k][0], min(LIMITS[k][1], int(saved.get(m, {}).get(k, v)) if isinstance(saved.get(m), dict) and isinstance(saved[m].get(k, v), (int, float)) else v)) for k, v in table.items()} for m, table in SIZES.items()}
        self.one = shelfstore.fresh("9:16" if self.mode == "reel" else "16:9")
        self.arts, self.magnet, self.drawer = {}, True, False
        self.mic, self.mic_rolling, self.voice_at, self.picking = None, False, 0.0, None
        self.clipboard, self.gone = None, set()             # скопированные клипы и файлы, которых нет на диске
        self.keyed = QTimer(self)                           # головка встала: у клипа с ключами цифры справа другие
        self.keyed.setSingleShot(True)
        self.keyed.setInterval(140)
        self.keyed.timeout.connect(self.follow_keys)
        self.busy_, self.message, self.typing = {}, "", None
        self.signals = Signals()
        self.signals.imported.connect(self.imported)
        self.signals.art.connect(self.got_art)
        self.signals.task.connect(self.task_step)
        self.signals.done.connect(self.task_done)
        self.engine = Engine(self.project, self)
        self.engine.proxies.enabled = self.box.host.settings.get("cut_proxy", True) is not False
        self.prep = Work(self)
        self.prep.progress.connect(lambda share, words: self.say(f"{words}, {round(share * 100)}%"))
        self.prep.finished.connect(self.reversed_ready)
        self.history = History(self.project)
        self.view, self.ribbon = View(self), Ribbon(self)
        self.view.zones = zones.clean(self.box.host.settings.get("cut_zones"))
        self.zones_saver = QTimer(self)                   # пока ведут ползунок, на диск не пишем
        self.zones_saver.setSingleShot(True)
        self.zones_saver.setInterval(600)
        self.zones_saver.timeout.connect(self.remember)
        fx.ready()
        self.shelf, self.props = Shelf(self), Props(self)
        self.modes = Views(self, self.mode)               # «Вид»: такая же плашка, что у стрелок; слова в подсказке
        self.modes.changed.connect(self.turn_mode)
        self.sight = None                                 # где пишем «Вид»; None — тесно, уступаем место названию
        self.paint_button = Bar(self, lambda: [("grade", "sun", "Цвет", "Цвет: Log, LUT, колёса и кривые", False, True)])
        self.paint_button.pressed.connect(lambda _: self.open_studio())
        self.save = Flat("Экспорт", "cut:export", True, self.export_clicked, 38)
        self.save.setParent(self)
        self.pill = ExportPill(self, lambda: self.work.cancel(), self.lay)   # встаёт на место «Экспорт», пока идёт экспорт
        self.cramped = False                             # тесно под кадром: без «в начало» и «в конец», они есть на клавишах
        self.play_bar = Bar(self, lambda: [b for b in [("home", "cut:home", "", "В начало", False, True), ("prev", "cut:prev", "", "Кадр назад, ←", False, True), ("play", "cut:pause" if self.engine.playing else "cut:play", "", "Играть, пробел", False, bool(self.project.clips)),
                                           ("next", "cut:nxt", "", "Кадр вперёд, →", False, True), ("end", "cut:end", "", "В конец", False, True),
                                           ("zones", "cut:phone", "", "Как в Instagram, TikTok и Shorts, G", self.view.guides, True), ("full", "cut:full", "", "На весь экран, F11", getattr(self, "stage", None) is not None, bool(self.project.clips))]
                                           if not (self.cramped and b[0] in ("home", "end"))], 40)
        chosen = lambda: self.project.get(self.ribbon.selected)
        here = lambda: self.project.at("main", self.engine.t) is not None
        # строка над лентой, как у монтажных программ: слева правка, посередине речь, справа вид ленты
        self.edit_bar = Bar(self, lambda: [("add", "cut:plus", "", "Добавить файлы", False, True), ("|", "", "", "", False, False),
                                           ("undo", "cut:undo", "", "Отменить, Ctrl+Z", False, bool(self.history.past)), ("redo", "cut:redo", "", "Вернуть, Ctrl+Y", False, bool(self.history.future)), ("|", "", "", "", False, False),
                                           ("split", "cut:split", "", "Разрезать у головки, S", False, bool(self.project.clips)), ("trim_a", "cut:trima", "", "Отрезать до головки, Q", False, here()),
                                           ("trim_b", "cut:trimb", "", "Отрезать после головки, W", False, here()), ("delete", "cut:bin", "", "Удалить и сомкнуть, Delete", False, chosen() is not None),
                                           ("marker", "cut:marker", "", "Маркер, M", False, bool(self.project.clips)), ("freeze", "cut:snow", "", "Стоп-кадр, F", False, here()),
                                           ("copy", "cut:copy", "", "Копия рядом, Ctrl+D", False, chosen() is not None)], 32)
        self.smart_bar = Bar(self, lambda: [("say", "cut:word", "", "Монтаж текстом", self.shelf.key == "say" and (self.mode != "film" or self.drawer), True), ("tight", "cut:tight", "", "Убрать паузы и «эм»", False, True),
                                            ("caps", "cut:caps", "", "Субтитры по словам", captions.state(self.project)["on"], True)], 32)
        self.look_bar = Bar(self, lambda: [("voice", "mic", "", "Озвучить с микрофона", bool(self.voicing), True), ("|", "", "", "", False, False),
                                           ("magnet", "cut:magnet", "", "Магнит, N", self.magnet, True), ("|", "", "", "", False, False),
                                           ("fit", "cut:fit", "", "Весь ролик", False, True), ("zout", "cut:zout", "", "Мельче", False, True)], 32)
        self.stage, self.away = None, False              # окно во весь экран; просмотр уехал на другой монитор
        self.sheet = None                                 # открытое окно экспорта
        self.zin_bar = Bar(self, lambda: [("zin", "cut:plus", "", "Крупнее", False, True)], 32)
        self.zoomer = Zoom(self)
        for bar in (self.edit_bar, self.smart_bar, self.look_bar, self.zin_bar):
            bar.flat = bar.bare = True
        self.play_bar.bare = True
        for bar in (self.play_bar, self.edit_bar, self.smart_bar, self.look_bar, self.zin_bar):
            bar.pressed.connect(self.act)
        self.grips = {k: Grip(self, k) for k in "lrh"}
        self.start = Start(self)
        self.start.born.connect(self.ask_new)
        self.start.opened.connect(self.open)
        self.start.dropped.connect(self.forget)
        self.start.asked.connect(self.choose_files)
        self.start.refresh()
        self.view.clicked.connect(lambda: self.act("play"))
        self.view.picked.connect(self.pick)
        self.view.moved.connect(self.view.update)
        self.view.placed.connect(lambda: self.commit(False))
        self.ribbon.seeked.connect(self.scrub)
        self.ribbon.picked.connect(self.selected)
        self.ribbon.changed.connect(self.commit)
        self.ribbon.asked.connect(self.clip_menu)
        self.ribbon.joined.connect(self.join_asked)
        self.ribbon.dropped.connect(self.drop_on)
        self.ribbon.lane.connect(self.lane_menu)
        self.engine.redraw.connect(self.view.update)
        self.engine.moved.connect(self.head_moved)
        self.engine.state.connect(lambda _: self.play_bar.update())
        self.engine.broken.connect(lambda path: self.say(f"Не открывается: {os.path.basename(path)}"))
        self.studio = studio.Studio(self)
        self.saver = QTimer(self)
        self.saver.setSingleShot(True)
        self.saver.setInterval(700)
        self.saver.timeout.connect(self.store)
        self.settle = QTimer(self)                          # ползунок остановился: правка ложится в историю одним шагом
        self.settle.setSingleShot(True)
        self.settle.setInterval(450)
        self.settle.timeout.connect(lambda: self.commit(False, False))
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.say(""))
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.shelf.show_tab("film")
        self.back_btn.paintEvent = darkened(self.back_btn.paintEvent)   # «←» общая для всех инструментов, здесь тёмная
        self.back_btn.clicked.disconnect()
        self.back_btn.clicked.connect(lambda _=False: self.escape() or box.back())
        self.show_start(True)

    @property
    def project(self):
        return self.one["project"]

    @property
    def library(self):
        return self.one["library"]

    # --- раскладка -------------------------------------------------------------
    def arrange(self):
        if hasattr(self, "start"):
            self.lay()

    def lay(self):
        place_header(self, TOP, SIDE)
        w, h, start = self.width(), self.height(), self.starting
        self.start.setGeometry(SIDE, TOP + 52, w - 2 * SIDE, h - TOP - 52 - 16)
        busy = self.pill.busy
        self.save.setVisible(not busy and not start)
        self.pill.setVisible(busy and not start)
        anchor = self.pill if busy else self.save
        x = w - SIDE - anchor.width()
        anchor.move(x, TOP + 1)
        # вид стоит у отмены и «Экспорт». Тесно — сначала уходит слово «Вид», потом сокращается подсказка под названием
        self.modes.move(x - (0 if start else 8) - self.modes.width(), TOP + 1)
        word = QRectF(self.modes.x() - 38, TOP + 1, 30, self.modes.height())
        self.sight = word if not start and word.left() >= SIDE + 330 else None
        self.paint_button.fit()
        self.paint_button.move(int((self.sight.left() if self.sight else self.modes.x()) - 8 - self.paint_button.width()), TOP + 1)
        self.studio.setGeometry(0, TOP + 48, w, h - TOP - 48)
        self.update()
        if start:
            return
        size, top, low = self.sizes[self.mode], TOP + 54, h - 18
        tools_bars = (self.edit_bar, self.smart_bar, self.look_bar, self.zin_bar)
        self.cramped = self.play_bar.slim = False
        for bar in (self.play_bar, *tools_bars):
            bar.slim = False
            bar.fit()
        self.zoomer.show()
        need = sum(bar.width() for bar in tools_bars) + self.zoomer.width() + 16
        most = max(LIMITS["h"][0], h - top - 330)
        ribbon = min(size["h"], most)
        self.ribbon.side = 16 if self.mode == "film" else 44
        self.ribbon.over_bar = self.mode != "film"
        self.view.radius = 24.0
        mode, floating = self.mode, self.mode == "film"
        self.shelf.folded, self.props.floating = floating and not self.drawer, floating
        if self.away:                                       # просмотр на другом мониторе: панели берут всю ширину
            right = w - SIDE
        elif mode == "reel":                                # кадр справа во всю высоту
            tall = low - top
            wide = min(round(tall * self.project.size[0] / self.project.size[1]), round(w * .42))
            if need > w - 2 * SIDE - GAP - wide:            # ряд значков не влезает рядом с кадром — сжимаем, а не наезжаем
                for bar in tools_bars:
                    bar.slim = True
                    bar.fit()
                self.zoomer.hide()
                wide = min(wide, w - 2 * SIDE - GAP - sum(bar.width() for bar in tools_bars) - 16)
            self.view.setGeometry(w - SIDE - wide, top, wide, tall)
            right = w - SIDE - wide - GAP
        else:
            right = w - SIDE
        tape = low - ribbon
        tools = tape - 36
        self.strip = QRectF(SIDE, tools, right - SIDE, 34)
        self.ribbon.setGeometry(SIDE, tape, right - SIDE, ribbon)
        self.edit_bar.move(SIDE + 4, tools + 1)
        self.zin_bar.move(int(right - 4 - self.zin_bar.width()), tools + 1)
        self.zoomer.move(self.zin_bar.x() - self.zoomer.width(), tools + 3)
        self.look_bar.move((self.zin_bar.x() - self.zoomer.width() if not self.zoomer.isHidden() else self.zin_bar.x()) - self.look_bar.width(), tools + 1)
        left_end, right_start = self.edit_bar.geometry().right() + 9, self.look_bar.x() - 8
        middle = (SIDE + right - self.smart_bar.width()) // 2
        self.smart_bar.move(int(max(left_end, min(middle, right_start - self.smart_bar.width()))), tools + 1)
        if self.away:
            floor = tools - 48
            l = int((w - 2 * SIDE - GAP) * .52)
            self.shelf.folded, self.props.floating = False, False
            self.shelf.setGeometry(SIDE, top, l, floor - top)
            self.props.setGeometry(SIDE + l + GAP, top, w - 2 * SIDE - l - GAP, floor - top)
            self.play_bar.move(self.clear_of_clock((w - self.play_bar.width()) // 2, SIDE + 4, w - SIDE), floor + 5)
            self.clock_at = QRectF(SIDE + 4, floor + 5, 150, 40)
        elif mode == "table":
            l, r, floor = size["l"], min(size["r"], w // 3), tools - 8
            self.shelf.setGeometry(SIDE, top, l, floor - top)
            self.props.setGeometry(w - SIDE - r, top, r, floor - top)
            left, wide = SIDE + l + GAP, w - 2 * SIDE - l - r - 2 * GAP
            self.view.setGeometry(left, top, wide, floor - top - 46)
            self.play_bar.move(self.clear_of_clock(left + (wide - self.play_bar.width()) // 2, left + 4, left + wide), floor - 40)
            self.clock_at = QRectF(left + 4, floor - 40, 150, 40)
            self.grips["l"].setGeometry(SIDE + l - 1, top + 30, GAP + 2, floor - top - 60)
            self.grips["r"].setGeometry(w - SIDE - r - GAP - 1, top + 30, GAP + 2, floor - top - 60)
        elif mode == "film":
            self.view.setGeometry(SIDE + 60, top, w - 2 * SIDE - 60, tools - 52 - top)
            high = min(6 * 46 + 6, tools - 16 - top)
            self.shelf.setGeometry(SIDE, top, 50 if self.shelf.folded else size["l"], high if self.shelf.folded else tools - 8 - top)
            r = min(size["r"], w // 3)
            self.props.setGeometry(w - SIDE - r - 12, top + 12, r, min(430, tools - 32 - top))
            self.play_bar.move((w - self.play_bar.width()) // 2 - 40, tools - 46)
            self.clock_at = QRectF(self.play_bar.geometry().right() + 12, tools - 46, 150, 40)
        else:
            floor, l = tools - 48, min(size["l"], (right - SIDE) // 2)
            self.shelf.setGeometry(SIDE, top, l, floor - top)
            self.props.setGeometry(SIDE + l + GAP, top, right - SIDE - l - GAP, floor - top)
            self.play_bar.move(self.clear_of_clock(SIDE + (right - SIDE - self.play_bar.width()) // 2, SIDE + 4, right), floor + 5)
            self.clock_at = QRectF(SIDE + 4, floor + 5, 150, 40)
            self.grips["l"].setGeometry(SIDE + l - 1, top + 30, GAP + 2, floor - top - 60)
        self.grips["h"].setGeometry(SIDE + 80, tools - 7, right - SIDE - 160, 7)
        for key, grip in self.grips.items():
            grip.setVisible(key == "h" or not self.away and (mode == "table" or key == "l" and mode == "reel"))
            grip.raise_()
        if getattr(self, "studio", None) and self.studio.isVisible():
            self.studio.raise_()
        self.view.setVisible(not self.away)
        floating = floating and not self.away
        self.props.setVisible(not floating or self.project.get(self.ribbon.selected) is not None)
        if floating:
            self.shelf.raise_()
            self.props.raise_()
        if getattr(self, "sheet", None) is not None:        # окно экспорта всегда поверх, и ручек панелей тоже
            self.sheet.raise_()
        self.update()

    # --- во весь экран и на второй монитор ------------------------------
    def full_asked(self):
        if self.stage is not None:
            return self.stage.leave()
        here = self.screen()
        others = [s for s in QGuiApplication.screens() if s is not here]
        if not others:
            return self.full(here, "here")
        sign = lambda name: (lambda p, rect, colour: art.sign(p, name, rect, colour))
        rows = [("На весь этот экран", lambda: self.full(here, "here"), sign("cut:full"))]
        for n, screen in enumerate(others, 2):
            name = "второй монитор" if len(others) == 1 else f"монитор {n}"
            rows += [(f"Дублировать на {name}", lambda screen=screen: self.full(screen, "copy"), sign("cut:copy")),
                     (f"Перенести на {name}", lambda screen=screen: self.full(screen, "move"), sign("cut:screen"))]
        self.menu = menu(self, rows)
        self.menu.popup(self.play_bar.mapToGlobal(self.play_bar.rect().topRight()))

    def full(self, screen, mode):
        from .stage import Stage
        if self.stage is not None:
            self.stage.leave(True)
        self.stage = Stage(self, screen, mode, Bar, self.stage_clock)
        if mode == "move":
            self.away = True
            self.lay()
        self.stage.open()
        self.play_bar.update()

    def stage_left(self, stage):
        if stage is not self.stage:
            return
        self.stage = None
        if self.away:
            self.away = False
            if not self.starting:
                self.lay()
        self.play_bar.update()
        self.view.update()

    def stage_clock(self, p, box, t, total):
        words = tall_time(t, True)
        text(p, box, words, 14, T["fg"], 800, True, LEFT)
        wide = QFontMetricsF(face(14, 800, True)).horizontalAdvance(words)
        text(p, box.adjusted(wide + 8, 1, 0, 0), "из " + tall_time(total, True), 11.5, T["mu"], 500, align=LEFT)

    def clear_of_clock(self, middle, clock, right):
        """Кнопки плеера стоят по центру, но не наезжают на «0:00 из 0:00» слева."""
        wide = QFontMetricsF(face(16, 800, True)).horizontalAdvance("00:00,0") + 9 \
            + QFontMetricsF(face(12, 500)).horizontalAdvance("из 00:00,0")
        if right - clock - wide - 8 < self.play_bar.width():
            self.cramped = True
            self.play_bar.fit()
            if right - clock - wide - 8 < self.play_bar.width():
                self.play_bar.slim = True
                self.play_bar.fit()
        return int(min(max(middle, clock + wide + 8), right - self.play_bar.width()))

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        if not self.starting and getattr(self, "strip", None):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(self.strip, 8, 8)
        header(p, self.title, self.status(), TOP, SIDE, (self.paint_button.x() if not self.starting else self.modes.x()) - SIDE - 66)
        if self.sight and not self.starting:
            text(p, self.sight, "Вид", 12.5, T["mu"], 600)
        if self.starting or not hasattr(self, "clock_at"):
            return
        text(p, self.clock_at, tall_time(self.engine.t, True), 16, T["fg"], 800, True, LEFT)
        wide = QFontMetricsF(face(16, 800, True)).horizontalAdvance(tall_time(self.engine.t, True))
        text(p, self.clock_at.adjusted(wide + 9, 1, 0, 0), "из " + tall_time(self.project.duration(), True), 12, T["mu"], 500, align=LEFT)

    def status(self):
        if self.message:
            return self.message
        if self.work.running:
            return self.work.caption or "Собираю ролик"          # проценты — в капсуле справа
        if self.busy_:
            _, (share, words) = next(reversed(self.busy_.items()))
            return f"{words}, {round(share * 100)}%"
        if self.starting:
            return "Проекты сохраняются сами"
        words = f"{self.one['name'] or shelfstore.title(self.one)}, {FORMATS[self.project.fmt][0]}×{FORMATS[self.project.fmt][1]}"
        return words if self.width() < 960 else f"{words}, {self.project.fps} к/с, сохранено"

    def say(self, words):
        self.message = words
        if words:
            self.quiet.start(5000)
        self.update()

    def turn_mode(self, mode):
        if mode == self.mode:
            return
        voiceparts.melt(self, TOP + 48)
        self.modes.blockSignals(True)
        self.modes.select(mode)             # режим мог сменить и LOVI AI
        self.modes.blockSignals(False)
        self.mode, self.drawer = mode, False
        self.box.host.settings["cut_mode"] = mode
        self.remember()
        if mode == "reel" and not self.project.clips:
            self.set_format("9:16")
        self.lay()
        self.ribbon.fit()
        self.say(ABOUT[mode])

    def remember(self):
        self.box.host.settings["cut_sizes"] = self.sizes
        from ..store import save_settings
        save_settings(self.box.host.settings)

    def show_start(self, on):
        self.starting = on
        for item in (self.view, self.ribbon, self.shelf, self.props, self.play_bar, self.edit_bar, self.smart_bar, self.look_bar, self.zin_bar, self.zoomer, *self.grips.values(), self.save, self.paint_button):
            item.setVisible(not on)
        if on:
            self.studio.hide()
        self.modes.setVisible(not on)                       # как разложить окна, решают в самом монтаже
        self.start.setVisible(on)
        if on:
            self.start.refresh()
        self.lay()
        self.update()

    def shelf_asked(self, key):
        """Раздел слева. В «Ленте» он выезжает поверх кадра, повторный щелчок прячет."""
        if self.mode == "film":
            self.drawer = not (self.drawer and self.shelf.key == key)
        self.shelf.folded = self.mode == "film" and not self.drawer
        self.shelf.show_tab(key)
        self.lay()
        self.smart_bar.update()

    # --- проекты ----------------------------------------------------------------
    def use(self, one):
        """Открыть проект: лента, просмотр и история начинаются с него."""
        self.engine.close()
        self.one = one
        self.engine.project = self.project
        self.engine.t = 0.0
        self.history = History(self.project)
        self.ribbon.selected = None
        self.show_start(False)
        for info in self.library.values():
            self.draw_art(info)
        self.refresh_titles()
        self.ribbon.fit()
        self.after(True)
        self.setFocus()
        gone = self.project.missing()
        if gone:
            self.say("Не нашёл файлы: " + ", ".join(os.path.basename(g) for g in gone[:3]) + ". Правый клик по клипу: «Найти файл»")

    def ask_new(self, fmt):
        """Щелчок по формату на старте: то же окно проекта, формат уже выбран."""
        if not own_size(fmt) and fmt not in FORMATS:
            fmt = "16:9"
        def done(made):
            self.keep_setup(made)
            self.new(made["fmt"], made)

        if self.sheet is None:
            self.sheet = newproject.Setup(self, newproject.remembered(self.box.host.settings, fmt), True, done)
            self.sheet.open()

    def keep_setup(self, made):
        host = self.box.host
        host.set_option("cut_new", {key: made[key] for key in ("fps", "rate", "back")})
        if own_size(made["fmt"]):
            host.set_option("cut_custom", made["fmt"])

    def new(self, fmt, setup=None):
        setup = setup or newproject.remembered(self.box.host.settings, fmt)
        one = shelfstore.fresh(fmt)
        one["name"] = setup["name"]
        for key in ("fps", "rate", "back"):
            setattr(one["project"], key, setup[key])
        self.use(one)
        if self.project.size[0] * 16 == self.project.size[1] * 9 and self.mode != "reel" and "cut_mode" not in self.box.host.settings:
            self.modes.select("reel")

    def open(self, ident):
        try:
            self.use(shelfstore.load(ident))
        except (OSError, ValueError):
            self.say("Этот проект не открывается")

    def forget(self, ident):
        name = next((r[1] for r in self.start.rows if r[0] == ident), "проект")
        ask_sure(self.window(), f"Удалить «{name}»?", ["Сами видео и фото останутся на месте"], on_yes=lambda: self.melt_project(ident))

    def melt_project(self, ident):
        box, act = self.start.cards().get("p:" + ident), lambda: (shelfstore.drop(ident), self.start.refresh())
        act() if box is None else haze.remove(self.start, box, act, rows=False, gap=12)

    def store(self):
        try:
            shelfstore.save(self.one, self.cover())
        except OSError:
            self.say("Не сохраняется: проверь место на диске")

    def cover(self):
        """Картинка проекта для «Недавних»."""
        first = next((c for c in self.project.on("main")), None)
        if first is not None:
            sharp = sharp_cover(first)
            if sharp is not None:
                return sharp
        thumbs = self.arts.get(first.path, (None, None))[0] if first else None
        return thumbs[len(thumbs) // 3] if thumbs else None

    # --- материалы ----------------------------------------------------------------
    ghost = staticmethod(ghost)

    def art_of(self, clip):
        found = self.arts.get(clip.path)
        return found if found else (None, None)

    def title_of(self, clip):
        if clip.kind == "text":
            return clip.text.split("\n")[0] or "Титр"
        if clip.look.get("made") == "grad":
            return "Градиент"
        if clip.look.get("made"):
            return next(name for key, name in made.FORMS if key == made.clean(clip.look)["form"])
        info = self.library.get(clip.path)
        return os.path.splitext(info["title"] if info else clip.name)[0]

    def take(self, paths, where=None):
        """Разобрать файлы в стороне. where — (дорожка, секунда), если их бросили на ленту."""
        paths = [p for p in paths if p.lower().endswith(FILES) or p.lower().endswith(shelfstore.BOTH)]
        if not paths:
            return self.say("Нужны видео, фото или музыка")
        if paths[0].lower().endswith(shelfstore.BOTH):
            try:
                with open(paths[0], encoding="utf-8") as file:
                    return self.use(shelfstore.unpack(file.read()))
            except (OSError, ValueError):
                return self.say("Этот проект не открывается")
        self.say("Читаю файлы")
        where = list(where) if where else where

        def run():
            for path in paths:
                try:
                    self.signals.imported.emit(media.probe(path, shelfstore.cache()), where, "")
                except Exception as error:                      # плохой файл не роняет редактор
                    self.signals.imported.emit(None, where, f"{os.path.basename(path)}: {error if isinstance(error, convert.Failed) else 'не открывается'}")
        threading.Thread(target=run, daemon=True).start()

    def imported(self, info, where, error):
        if error:
            return self.say(error)
        self.say("")
        if self.starting:                                       # бросили файлы на стартовый экран: форма — по первому видео
            tall = info["height"] > info["width"]
            self.new("9:16" if tall else "16:9")
        new = info["path"] not in self.library
        self.library[info["path"]] = info
        if new:
            self.draw_art(info)
        if where:
            clip = self.put(info["path"], *where)
            if clip is None and isinstance(where, list):
                where = None                                    # дорожка заперта: файл остаётся в материалах
            if clip is not None and isinstance(where, list) and clip.track == where[0]:
                where[1] = clip.end                             # следующий из этой же пачки встанет за ним, а не перед ним
        if self.shelf.key == "film":
            self.shelf.build()
        self.saver.start()

    def draw_art(self, info):
        path = info["path"]
        if path in self.arts:
            return
        self.arts[path] = (None, None)

        def run():
            thumbs, wave = [], None
            try:
                if info["kind"] == "image":
                    shot = QImage(path)
                    thumbs = [shot.scaled(256, 144, Qt.KeepAspectRatio, Qt.SmoothTransformation)] if not shot.isNull() else []
                elif info["kind"] == "video":
                    count = max(1, min(14, round(info["length"] / 1.5)))
                    for n in range(count):
                        shot = QImage.fromData(media.frame(path, (n + .5) * info["length"] / count, 108, info.get("hdr", "")) or b"")
                        if not shot.isNull():
                            thumbs.append(shot)
                        if n in (0, count // 2):
                            self.signals.art.emit(path, list(thumbs), None)
                if info["sound"] or info["kind"] == "audio":
                    wave = media.peaks(path)
            except Exception:
                journal.note()                                            # без миниатюры клип всё равно работает
            try:
                self.signals.art.emit(path, thumbs, wave)
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()

    def got_art(self, path, thumbs, wave):
        self.arts[path] = (thumbs or None, wave)
        self.ribbon.update()
        if self.shelf.key in ("film", "fx") and self.shelf.isVisible():
            for row in getattr(self.shelf.area.widget(), "findChildren", lambda *_: [])(QWidget):
                for one in getattr(row, "rows", []):
                    if one.get("key") == path and thumbs:
                        one["shot"] = thumbs[0]
                        row.update()

    def choose_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Видео, фото, музыка", self.home(), "Материалы (" + " ".join("*" + e for e in FILES) + ")")
        if paths:
            self.take(paths, ("main", 0.0) if self.starting else None)

    def choose_music(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Музыка", self.home(), "Звук (" + " ".join("*" + e for e in convert.AUDIO_TYPES) + ")")
        if paths:
            self.take(paths, ("sound", 0.0))

    def copy_credits(self):
        from . import tunes
        QApplication.clipboard().setText("\n".join(tunes.credits([c.path for c in self.project.clips])))
        self.say("Подписи скопированы")

    def home(self):
        return str(self.box.host.settings.get("folder") or os.path.expanduser("~"))

    @property
    def held(self):
        """Выбранные материалы: пути. Живут, пока открыт проект."""
        if getattr(self, "held_in", None) is not self.library:
            self.held_in, self.held_ = self.library, set()
        return self.held_

    @held.setter
    def held(self, paths):
        self.held_in, self.held_ = self.library, set(paths)

    def material_menu(self, paths, at):
        path, many = paths[0], len(paths) > 1
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        rows = [("Вставить у головки", lambda: self.insert_many(paths), sign("cut:plus"))]
        if not many and self.library[path]["kind"] != "audio":
            rows.append(("Положить поверх", lambda: self.put(path, "over", self.engine.t), sign("cut:image")))
        rows.append(("Убрать из материалов", lambda: self.throw(paths), sign("cut:bin")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def throw(self, paths):
        busy = {c.path for c in self.project.clips} & set(paths)
        going = [path for path in paths if path not in busy]
        grid = next((g for g in self.shelf.findChildren(Bin) if g.isVisible()), None)
        for n, row in enumerate(grid.rows if grid else ()):
            if row["key"] in going:
                haze.puff(grid, grid.cell(n), quick=True)
        for path in going:
            self.library.pop(path, None)
            self.held.discard(path)
        if busy:
            self.say("Этот файл стоит на ленте: сначала убери клип" if len(paths) == 1 else f"Стоят на ленте, оставил: {len(busy)}")
        self.shelf.build()
        self.saver.start()

    def insert_many(self, paths):
        """Умная вставка: видео и фото в ближайший стык друг за другом, звук под головку."""
        self.lay_out(paths, "main", self.engine.t, 0.0 if not self.project.on("sound") else self.engine.t)

    def lay_out(self, paths, track, t, sound=None):
        """Несколько файлов подряд одной правкой: Ctrl+Z убирает их разом."""
        paths = [p for p in paths if p in self.library]
        gone = [p for p in paths if not os.path.isfile(p)]
        paths, sound = [p for p in paths if p not in gone], t if sound is None else sound
        if gone:
            self.say("Файл пропал с диска" if len(gone) == 1 else f"Пропали с диска: {len(gone)}")
        for n, path in enumerate(paths):
            loud = self.library[path]["kind"] == "audio"
            clip = self.put(path, "sound" if loud and sort(track) != "sound" else track, sound if loud else t, n == len(paths) - 1)
            if clip is None:                                    # заперто: то, что уже легло, остаётся одной правкой
                return self.commit()
            if loud:
                sound = clip.end
            else:
                t = clip.end

    def drop_on(self, what, track, t):
        self.take(what, (track, t)) if isinstance(what, list) else self.lay_out(what, track, t)

    def put(self, path, track, t, last=True):
        """Поставить клип. last=False — за ним сразу встанут ещё, правку заканчивает последний."""
        info = self.library.get(path)
        if not info or not os.path.isfile(path):
            return self.say("Файл пропал с диска")
        self.engine.pause()
        first, total = not self.project.clips, self.project.duration()
        kind = "sound" if info["kind"] == "audio" else "over" if sort(track) == "over" else "main"
        if kind == "main" and self.project.flag("main", "lock") or kind != "main" and self.project.open_track(kind) is None:
            return self.say("Дорожка заперта")
        if info["kind"] == "audio":
            track = self.project.open_track(track if sort(track) == "sound" else "sound")
            free = next((name for name in (track, "sound", "sound2") if not self.project.flag(name, "lock") and self.project.free_start(name, t, min(1.0, info["length"])) == self.project.q(t)), track)
            clip = self.project.add(info, free, t)
            if total and clip.end > total:                      # музыка не длиннее ролика и мягко затихает
                clip.dur = self.project.q(max(1.0, total - clip.start))
                clip.fade_out = min(1.5, clip.dur / 3)
        elif sort(track) == "over":
            track = self.project.open_track(track)
            free = next((name for name in (track, "over", "over2") if not self.project.flag(name, "lock") and self.project.free_start(name, t, 1.0) == self.project.q(t)), track)
            clip = self.project.add(info, free, t, dur=min(5.0, info["length"] or 4.0))
        else:
            clip = self.project.insert(info, t)
        if not last:
            return clip
        self.ribbon.selected = clip.id
        self.commit()
        self.selected(clip.id)
        if first:
            self.ribbon.fit()
        self.scrub(clip.start + .02)
        return clip

    # --- правки ---------------------------------------------------------------------
    def commit(self, rebuild=True, panels=True):
        self.settle.stop()
        if self.history.commit():
            self.saver.start()
        self.after(rebuild, panels)

    def after(self, rebuild=True, panels=True):
        self.gone = set(self.project.missing())
        if rebuild:
            self.engine.refresh()
        else:
            self.engine.sync()
        if panels:
            self.props.build(self.ribbon.selected if self.project.get(self.ribbon.selected) else None)
            if self.shelf.key != "film":
                self.shelf.build()
            self.props.setVisible(not self.starting and (self.mode != "film" or self.props.clip is not None))
        for bar in (self.edit_bar, self.smart_bar, self.look_bar, self.play_bar):
            bar.fit()
        if self.ribbon.fitted:
            self.ribbon.fit()
        self.ribbon.update()
        self.view.update()
        self.update()

    def touched(self):
        """Правят мышью прямо сейчас: только перерисовать."""
        self.view.update()
        self.update()

    def pick(self, ident):
        self.ribbon.pick(ident)

    def selected(self, ident):
        self.props.build(ident)
        self.props.setVisible(self.mode != "film" or ident is not None)
        if self.shelf.key in ("fx", "style", "trans"):
            self.shelf.build()
        self.edit_bar.fit()
        self.view.update()

    def scrub(self, t):
        self.engine.pause()
        self.engine.seek(t)

    def seek(self, t):
        self.engine.seek(t)

    def head_moved(self, t):
        self.ribbon.follow(t)
        self.shelf.follow(t)
        self.update(self.clock_at.toAlignedRect().adjusted(-4, -4, 40, 4)) if hasattr(self, "clock_at") else None
        self.edit_bar.update()
        clip = self.project.get(self.ribbon.selected)
        if clip is not None and (clip.keys or clip.vkeys) and not self.engine.playing:
            self.keyed.start()

    def follow_keys(self):
        if not self.engine.playing and not self.settle.isActive():
            self.props.build(self.ribbon.selected)

    def chosen(self):
        return self.project.get(self.ribbon.selected) or self.project.at("main", self.engine.t)

    def act(self, key):
        if key == "full":
            return self.full_asked()
        getattr(self, "do_" + key)()

    def do_play(self):
        if self.voicing:                                       # пробел и кнопка «играть» тоже заканчивают запись
            return self.voice_stop()
        if self.project.clips:
            self.engine.toggle()

    def do_home(self):
        self.scrub(0.0)
        self.ribbon.offset = 0.0

    def do_end(self):
        self.scrub(self.project.duration())

    def do_prev(self):
        self.scrub(self.engine.t - 1 / self.project.fps)

    def do_next(self):
        self.scrub(self.engine.t + 1 / self.project.fps)

    def do_undo(self):
        self.step(self.history.undo)

    def do_redo(self):
        self.step(self.history.redo)

    def step(self, action):
        self.settle.stop()
        self.history.commit()
        if action():
            self.refresh_titles()
            self.saver.start()
            self.after()

    def do_add(self):
        self.choose_files()

    def do_trim_a(self):
        self.trim_here("a")

    def do_trim_b(self):
        self.trim_here("b")

    def do_marker(self):
        self.marker()

    def do_voice(self):
        self.voice_toggle()
        self.look_bar.update()

    def do_split(self):
        clip, t = self.project.get(self.ribbon.selected), self.engine.t
        if clip is None or not clip.covers(t):
            clip = self.project.at("main", t)
        right = clip and self.project.split(clip.id, t)
        if not right:
            return self.say("Дорожка заперта" if clip and self.project.locked(clip) else "Поставь головку внутрь клипа")
        self.ribbon.selected = right.id
        self.commit()

    def open_chosen(self):
        """Выделенные клипы, кроме запертых. Пусто — уже сказали почему."""
        idents = self.ribbon.chosen_ids()
        free = [i for i in idents if not self.project.locked(self.project.get(i))]
        if not free:
            self.say("Дорожка заперта" if idents else "Выбери клип")
        return free

    def do_delete(self):
        idents = self.open_chosen()
        if not idents:
            return
        self.project.remove(idents)
        self.ribbon.selected = None
        self.commit()

    def do_copy(self):
        idents = self.open_chosen()
        if not idents:
            return
        clip = self.project.get(self.ribbon.selected if self.ribbon.selected in idents else idents[0])
        if len(idents) > 1:                                     # копии рядом: сразу за самым правым из выделенных
            rows = self.project.copy(idents)
            made = self.project.paste(rows, max(self.project.get(i).end for i in idents))
            return self.took(made)
        if clip.track == "main":
            from dataclasses import replace, asdict
            from .model import Clip
            self.project.push(clip.end, clip.dur)
            self.project.last_id += 1
            made = Clip(**asdict(clip))
            made.id, made.start, made.join = self.project.last_id, clip.end, ""
            self.project.clips.append(made)
        else:
            made = self.project.duplicate(clip.id)
        self.ribbon.selected = made.id
        self.commit()

    def took(self, made):
        """Новые клипы выделены все разом."""
        if not made:
            return self.say("Дорожка заперта")
        self.refresh_titles()
        self.commit()
        self.ribbon.choose(made, made[0])

    def do_clip_copy(self):
        rows = self.project.copy(self.ribbon.chosen_ids())
        if not rows:
            return self.say("Выбери клип")
        self.clipboard = rows, {r["path"]: self.library[r["path"]] for r in rows if r["path"] in self.library}
        self.say("Скопировано" if len(rows) == 1 else f"Скопировано клипов: {len(rows)}")

    def do_cut(self):
        idents = self.open_chosen()
        if idents:
            self.ribbon.choose(idents)
            self.do_clip_copy()
            self.do_delete()

    def do_paste(self):
        if not self.clipboard:
            return self.say("Сначала скопируй клип: Ctrl+C")
        rows, files = self.clipboard
        self.engine.pause()
        for path, info in files.items():                        # из другого проекта: файл идёт в материалы вместе с клипом
            if path not in self.library:
                self.library[path] = info
                self.draw_art(info)
        self.took(self.project.paste(rows, self.engine.t))
        if self.shelf.key == "film":
            self.shelf.build()

    def do_all(self):
        self.ribbon.choose(c.id for c in self.project.clips)

    # --- ключевые кадры -------------------------------------------------------------
    def keyable(self):
        clip = self.project.get(self.ribbon.selected)
        if clip is None or clip.kind in ("audio", "adjust"):
            return self.say("Выбери видео, фото или титр")
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        return clip

    def do_key(self):
        """Поставить ключ под головкой или убрать стоящий."""
        clip = self.keyable()
        if clip is None:
            return
        self.engine.pause()
        t = self.engine.t
        if not clip.start - 1e-6 <= t <= clip.end + 1e-6:
            return self.say("Поставь головку внутрь клипа")
        if not clip.drop_key(t, self.project.fps):
            first = not clip.keys
            clip.set_key(t, self.project.fps)
            if first:
                self.say("Теперь передвинь головку и измени место, размер или прозрачность")
        self.props.open_ = "keys"
        self.commit()

    def key_jump(self, way):
        clip = self.project.get(self.ribbon.selected)
        points = [p for p in (clip.key_times() if clip else []) if (p - self.engine.t) * way > .5 / self.project.fps]
        if points:
            self.scrub(min(points) if way > 0 else max(points))
            self.props.build(clip.id)

    def key_clear(self):
        clip = self.keyable()
        if clip is not None and clip.keys:
            clip.clear_keys(self.engine.t)
            self.commit()

    # --- отрезок для экспорта -------------------------------------------------------
    def set_point(self, side):
        if not self.project.clips:
            return self.say("На ленте пусто")
        self.engine.pause()
        self.project.set_point(side, self.engine.t)
        self.commit(False, False)
        span = self.project.span()
        self.say(f"Отрезок {tall_time(span[0], True)}–{tall_time(span[1], True)}: выбери его в «Сохранить»" if span else "Отметка стоит")

    def do_in(self):
        self.set_point("in")

    def do_out(self):
        self.set_point("out")

    def clear_points(self):
        self.project.in_point = self.project.out_point = None
        self.commit(False, False)

    def do_freeze(self):
        clip = self.project.at("main", self.engine.t)
        if not clip or clip.kind != "video":
            return self.say("Стоп-кадр снимается с видео на главной дорожке")
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        self.engine.pause()
        t, second = self.engine.t, clip.source_at(self.engine.t)

        def ready(still):
            if self.project.get(clip.id) is None:
                return
            for other in [c for c in self.project.clips if c.track != "main" and not self.project.fixed(c) and c.start >= t - 1e-6]:
                other.start = self.project.q(other.start + 2.0)
            frozen = self.project.freeze(t, still)
            if frozen:
                self.library[still["path"]] = still
                self.draw_art(still)
                self.ribbon.selected = frozen.id
                self.commit()
        self.work_on("freeze", "Снимаю кадр", lambda say, stop: media.freeze(clip.path, second, shelfstore.cache(), clip.hdr), ready)

    def do_magnet(self):
        self.magnet = not self.magnet

    def do_zones(self):
        """Показать чужие кнопки поверх кадра и плашку настройки над кнопкой."""
        self.show_zones(True)
        spot = next((c[0] for c in self.play_bar.cells() if c[1] == "zones"), None)
        if spot is None or not self.play_bar.isVisible():
            return
        self.zones_panel = zones.Panel(self, self.view.zones, self.project.size, self.set_zones, lambda: self.show_zones(False))
        self.zones_panel.rise(self.play_bar.mapToGlobal(QPoint(round(spot.center().x()), 0)))

    def show_zones(self, on):
        self.view.show_zones(on)
        self.play_bar.update()

    def set_zones(self, kept):
        self.view.zones = zones.clean(kept)
        self.view.update()
        self.box.host.settings["cut_zones"] = self.view.zones
        self.zones_saver.start()

    def do_zin(self):
        self.ribbon.zoom(1.35)

    def do_zout(self):
        self.ribbon.zoom(1 / 1.35)

    def do_fit(self):
        self.ribbon.fit()

    def do_say(self):
        self.shelf_asked("say")

    def do_tight(self):
        self.tighten() if self.project.words() else self.listen(self.tighten)

    def do_caps(self):
        if not self.project.words():
            return self.listen(lambda: self.set_captions(on=True))
        self.set_captions(on=not captions.state(self.project)["on"])

    # --- свойства ----------------------------------------------------------------------
    def tweak(self, ident, key, value):
        """Ползунок под рукой: клип меняется сразу."""
        clip = self.project.get(ident)
        if clip is None or self.project.locked(clip):
            return
        value = round(value, 3) if isinstance(value, float) else value
        if key == "volume":
            if clip.vkeys:
                self.engine.pause()
            clip.set_volume(self.engine.t, value, self.project.fps)
        elif key in POSE:
            if clip.keys:
                self.engine.pause()
            clip.set_pose(self.engine.t, key, value, self.project.fps)
        else:
            if key.startswith("crop_"):                        # с двух краёв разом всё не отрезать
                other = {"crop_l": "crop_r", "crop_r": "crop_l", "crop_t": "crop_b", "crop_b": "crop_t"}[key]
                value = max(0.0, min(value, .9 - getattr(clip, other)))
            setattr(clip, key, value)
        if key == "volume":
            self.engine.sync()
        self.touched()
        self.ribbon.update()
        self.settle.start()

    def set_blend(self, ident, key):
        clip = self.project.get(ident)
        clip.blend = key
        self.commit(False)

    def toggle(self, ident, key):
        clip = self.project.get(ident)
        setattr(clip, key, not getattr(clip, key))
        if key == "mirror":                                     # обрезанный край остаётся тем же местом картинки
            clip.crop_l, clip.crop_r = clip.crop_r, clip.crop_l
        self.commit(False)

    def set_proxy(self, on):
        self.box.host.settings["cut_proxy"] = bool(on)
        from ..store import save_settings
        save_settings(self.box.host.settings)
        self.engine.proxies.enabled = bool(on)
        self.engine.refresh()

    def reverse(self, ident):
        """Развернуть клип задом наперёд (или вернуть). Файл с обратным ходом делается в стороне."""
        clip = self.project.get(ident)
        if clip is None or self.project.locked(clip):
            return
        if self.prep.running:
            return self.say("Дождись: ещё разворачиваю прошлый клип")
        self.engine.pause()
        if clip.ramp:
            return self.say("Сначала убери кривую скорости")
        if clip.rev:
            self.project.forward_clip(ident)
            return self.commit()
        start, span, path = clip.src, round(clip.dur * clip.speed, 6), clip.path
        video, sound, hdr, cache = clip.kind == "video", clip.sound or clip.kind == "audio", clip.hdr, shelfstore.cache()

        def run(say, stop):
            try:
                made = extra.reverse(path, start, span, video, sound, hdr, cache,
                                     lambda share: say(share, "Разворачиваю клип"), stop)
            except pdfmaker.Cancelled:
                raise toolwork.Cancelled() from None
            except convert.Failed as problem:
                raise toolwork.Failed(str(problem)) from None
            return ident, path, start, span, made

        self.prep.start(run)
        self.say("Разворачиваю клип…")

    def ramp_studio(self, ident):
        """Окно кривой скорости для клипа."""
        clip = self.project.get(ident)
        if self.sheet is None and clip is not None and not self.project.locked(clip):
            self.engine.pause()
            self.sheet = Ramp(self, ident)
            self.sheet.open()

    def apply_ramp(self, ident, points):
        """Посчитать клип с кривой скорости: отдельным файлом, в стороне от окна."""
        clip = self.project.get(ident)
        if clip is None or self.project.locked(clip):
            return
        if self.prep.running:
            return self.say("Дождись: ещё считаю прошлый клип")
        self.engine.pause()
        path, start, span = self.project.segment(ident)
        video, sound, cache, fps = clip.kind == "video", clip.sound or clip.kind == "audio", shelfstore.cache(), self.project.fps
        hdr = "" if clip.grade.get("cam") else (clip.ramp["hdr"] if clip.ramp else clip.hdr)

        def run(say, stop):
            try:
                made, total = ramp.bake(path, start, span, points, fps, video, sound, hdr, cache,
                                        lambda share: say(share, "Считаю кривую скорости"), stop)
            except pdfmaker.Cancelled:
                raise toolwork.Cancelled() from None
            except convert.Failed as problem:
                raise toolwork.Failed(str(problem)) from None
            return "ramp", ident, (path, start, span), made, total, points

        self.prep.start(run)
        self.say("Считаю кривую скорости…")

    def ramped_ready(self, ident, was, made, total, points):
        clip = self.project.get(ident)
        if clip is None or self.project.segment(ident) != was:
            return self.say("Клип изменился, примени кривую ещё раз")
        self.lend_art(was[0], made, total)
        end = clip.end
        self.project.ramped_clip(ident, made, total, points)
        self.follow(clip, end)
        self.commit()
        self.say("Готово: кривая скорости на клипе")

    def clear_ramp(self, ident):
        clip = self.project.get(ident)
        if clip is None or not clip.ramp or self.project.locked(clip):
            return
        self.engine.pause()
        end = clip.end
        self.project.plain_clip(ident)
        self.follow(clip, end)
        self.commit()

    def lend_art(self, path, made, length):
        """Имя, кадры и волна на ленте для посчитанного файла: те же, что у оригинала."""
        info = self.library.get(path)
        if info and made not in self.library:
            self.library[made] = {**info, "path": made, "length": length, "hdr": ""}
            self.draw_art(self.library[made])

    def follow(self, clip, end):
        """Клип главной дорожки стал длиннее или короче: наложения и звук правее едут за ним."""
        shift = self.project.q(clip.end - end)
        for other in self.project.clips if clip.track == "main" else ():
            if other.track in LAYERS and not self.project.locked(other) and other.start >= end - 1e-6:
                other.start = self.project.q(max(0.0, other.start + shift))

    def set_voice(self, ident, key):
        clip = self.project.get(ident)
        clip.fxv = key
        self.commit(False)
        self.listen_clip(ident, restart=True)

    def listen_clip(self, ident, restart=False):
        """Прослушать несколько секунд клипа со всей обработкой звука: так, как они прозвучат в ролике."""
        playing = self.ear is not None and self.ear.playbackState() == QMediaPlayer.PlayingState
        if self.ear is not None:
            self.ear.stop()
        clip = self.project.get(ident)
        if clip is None or playing and not restart:
            return
        self.engine.pause()
        target = os.path.join(tempfile.mkdtemp(prefix="lovi-ear-"), "sample.wav")
        try:
            subprocess.run(sample_command(clip, self.engine.t, self.project.rate, target), check=True, capture_output=True,
                           timeout=30, creationflags=convert.NO_WINDOW)
        except (subprocess.SubprocessError, OSError):
            journal.note()
            return self.say("Не получилось прослушать этот клип")
        if self.ear is None:
            self.ear, self.ear_out = QMediaPlayer(self), QAudioOutput(self)
            self.ear.setAudioOutput(self.ear_out)
            self.engine.state.connect(lambda on: on and self.ear.stop())
        self.ear.setSource(QUrl.fromLocalFile(target))
        self.ear.play()

    def reversed_ready(self, result, error, stopped):
        if stopped:
            return
        if error:
            return self.say("Не посчиталось: " + error)
        if result[0] == "ramp":
            return self.ramped_ready(*result[1:])
        ident, path, start, span, made = result
        clip = self.project.get(ident)
        # пока считали, клип могли удалить или подрезать: чужой отрезок не подставляем
        if clip is None or clip.path != path or clip.src != start or round(clip.dur * clip.speed, 6) != span:
            return self.say("Клип изменился, разверни ещё раз")
        self.lend_art(path, made, span)
        self.project.reversed_clip(ident, made, span)
        self.commit()
        self.say("Готово: клип идёт задом наперёд")

    def steady(self, ident):
        self.toggle(ident, "steady")
        if self.project.get(ident).steady:
            self.say("Дрожание уберу при сохранении ролика")

    def rotate(self, ident):
        clip = self.project.get(ident)
        clip.rotate = (clip.rotate + 90) % 360
        clip.crop_t, clip.crop_r, clip.crop_b, clip.crop_l = clip.crop_l, clip.crop_t, clip.crop_r, clip.crop_b
        self.commit(False)

    def reset_frame(self, ident):
        """Сброс блока «Кадр»: размер, место, прозрачность и подгонка. Ключи не трогаем."""
        clip = self.project.get(ident)
        if clip is None or self.project.locked(clip):
            return
        clip.scale, clip.x, clip.y, clip.opacity, clip.fill = 1.0, 0.0, 0.0, 1.0, False
        self.commit()
        self.props.build(ident)

    def uncrop(self, ident):
        clip = self.project.get(ident)
        clip.crop_l = clip.crop_t = clip.crop_r = clip.crop_b = 0.0
        self.commit(False)

    def set_speed(self, ident, speed):
        clip = self.project.get(ident)
        end = clip.end
        if self.project.set_speed(ident, speed):
            self.follow(clip, end)
            self.commit()

    def set_anim(self, ident, side, key):
        clip = self.project.get(ident)
        setattr(clip, "anim_" + side, key)
        if fx.has(key):
            setattr(clip, f"anim_{side}_dur", fx.long(key))
        self.commit(False)
        if key:
            self.engine.seek(max(0.0, clip.start if side == "in" else clip.end - clip.anim_out_dur - .2))
            self.engine.play()

    def set_look_of(self, ident, part, key):
        """Движение или эффект клипа; движение сразу проигрывается с начала клипа."""
        clip = self.project.get(ident)
        setattr(clip, part, key)
        self.commit(False)
        if key:
            self.engine.seek(clip.start)
            self.engine.play()

    def set_layout(self, ident, key):
        """Половина кадра, уголок или весь кадр: два клипа на разных дорожках дают разделённый экран."""
        clip = self.project.get(ident)
        _, _, scale, x, y, crop = next(row for row in motion.LAYOUTS if row[0] == key)
        clip.scale, clip.x, clip.y, clip.fill, clip.keys = scale, x, y, False, []
        clip.crop_l, clip.crop_t, clip.crop_r, clip.crop_b = crop
        self.commit(False)

    def detach(self, ident):
        made = self.project.detach_sound(ident)
        if not made:
            return self.say("На дорожке звука в этом месте занято")
        self.ribbon.selected = made.id
        self.commit()

    def open_studio(self, ident=None):
        clip = self.project.get(ident) if ident else self.tint_target()
        if clip is not None and clip.kind == "adjust":
            return self.say("Цвет корректирующего слоя меняется в панели справа")
        if clip is None or clip.kind not in ("video", "image"):
            return self.say("Сначала положи клип на ленту")
        if self.studio.isVisible():
            return self.studio.close_studio()
        voiceparts.melt(self, TOP + 48)
        self.studio.open(clip.id)

    def tint_target(self):
        clip = self.project.get(self.ribbon.selected)
        return clip if clip and clip.kind in ("video", "image", "adjust") else self.project.at("main", self.engine.t)

    def sample_of(self, clip):
        if clip and clip.kind == "adjust":                    # своей картинки у слоя нет: показываем кадр под ним
            clip = self.project.at("main", max(clip.start, min(self.engine.t, clip.end)))
        thumbs = self.art_of(clip)[0] if clip else None
        return thumbs[0] if thumbs else ghost("image")

    def set_mood(self, key, ident=None):
        clip = self.project.get(ident) if ident else self.tint_target()
        if clip is None:
            return self.say("Сначала положи клип на ленту")
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        clip.bright, clip.contrast, clip.sat, clip.warm = next(m[2] for m in colour.MOODS if m[0] == key)
        if not key:
            clip.grade = {}                     # «Как снято» снимает и работу из студии
        self.commit(False)

    def mood_all(self):
        source = self.tint_target()
        if source is None:
            return self.say("Сначала положи клип на ленту")
        for clip in self.project.clips:
            if clip.kind in ("video", "image") and not self.project.locked(clip):
                clip.bright, clip.contrast, clip.sat, clip.warm = source.bright, source.contrast, source.sat, source.warm
        self.commit(False)
        self.say("Весь ролик в одном цвете")

    def set_style(self, key):
        """Эффект из раздела «Эффекты» на выбранный клип или на тот, что под головкой."""
        clip = self.style_target()
        if clip is None:
            return self.say("Сначала положи клип на ленту")
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        clip.fx = key
        self.commit(False)
        if key and not self.engine.playing:
            self.engine.seek(max(clip.start, min(self.engine.t, clip.end - .1)))
            self.engine.play()

    def style_target(self):
        clip = self.project.get(self.ribbon.selected)
        return clip if clip and clip.kind in ("video", "image", "text") else self.project.at("main", self.engine.t)

    def style_all(self):
        source = self.style_target()
        if source is None:
            return self.say("Сначала положи клип на ленту")
        for clip in self.project.clips:
            if clip.kind in ("video", "image") and not self.project.locked(clip):
                clip.fx, clip.fx_power = source.fx, source.fx_power
        self.commit(False)
        self.say("Эффект стоит на всех клипах" if source.fx else "Эффекты сняты со всех клипов")

    def add_adjust(self):
        """Корректирующий слой от головки: его цвет ложится на всё, что под ним."""
        if not self.project.clips:
            return self.say("Сначала положи клип на ленту")
        self.engine.pause()
        clip = self.project.adjust(self.engine.t)
        if clip is None:
            return self.say("Нет свободной дорожки поверх")
        self.ribbon.selected = clip.id
        self.commit()
        self.selected(clip.id)

    # --- громкость по ключам -----------------------------------------------------------------
    def volume_key(self):
        """Поставить ключ громкости под головкой или убрать стоящий."""
        clip = self.project.get(self.ribbon.selected)
        if clip is None or self.project.locked(clip):
            return
        self.engine.pause()
        t, fps = self.engine.t, self.project.fps
        if not clip.covers(t) and abs(t - clip.end) > 1 / fps:
            return self.say("Поставь головку на этот клип")
        if not clip.drop_vkey(t, fps):
            clip.set_vkey(t, fps)
        self.commit(False)

    def volume_clear(self):
        clip = self.project.get(self.ribbon.selected)
        if clip is not None and not self.project.locked(clip):
            clip.clear_vkeys(self.engine.t)
            self.commit(False)

    # --- озвучка -----------------------------------------------------------------------------
    @property
    def voicing(self):
        return getattr(self, "mic", None) is not None and self.mic.on

    def voice_toggle(self):
        if self.voicing:
            return self.voice_stop()
        if not self.project.clips:
            return self.say("Сначала положи клип на ленту")
        if self.project.open_track("sound") is None:
            return self.say("Звуковые дорожки заперты")
        if getattr(self, "mic", None) is None:
            self.mic = rec.Recorder(self)
            self.mic.done.connect(self.voiced)
            self.mic.failed.connect(self.voice_failed)
            self.mic_clock = QTimer(self)
            self.mic_clock.setInterval(250)
            self.mic_clock.timeout.connect(self.voice_tick)
        self.engine.pause()
        self.voice_at = self.engine.t
        folder = shelfstore.data_dir() / "voice"
        folder.mkdir(parents=True, exist_ok=True)
        self.mic.start(str(folder))
        self.mic_clock.start()

    def voice_tick(self):
        if not self.voicing:
            return
        if not self.mic_rolling:                              # микрофон открылся: пускаем ролик, чтобы говорить под картинку
            self.mic_rolling = True
            self.engine.hush = True                           # без звука из колонок: иначе он попадёт в запись
            self.engine.play()
            if self.shelf.key == "music":
                self.shelf.build()
        s = int(self.mic.seconds())
        self.say(f"Пишу голос · {s // 60}:{s % 60:02d}")

    def voice_end(self):
        self.mic_clock.stop()
        self.mic_rolling = False
        self.engine.hush = False
        self.engine.pause()
        if self.shelf.key == "music":
            self.shelf.build()

    def voice_stop(self, keep=True):
        if self.voicing:
            self.mic.stop(keep)
        if getattr(self, "mic", None) is not None:
            self.voice_end()

    def voice_failed(self, why):
        self.voice_end()
        self.say(why)

    def voiced(self, path):
        try:
            info = media.probe(path, shelfstore.cache())
        except Exception:
            journal.note()
            return self.say("Запись не читается")
        info["title"] = "Озвучка"
        self.library[path] = info
        self.draw_art(info)
        at = self.project.q(self.voice_at)
        track = next((n for n in ("sound", "sound2") if not self.project.flag(n, "lock") and self.project.free_start(n, at, info["length"]) == at), None)
        clip = self.project.add(info, track or self.project.open_track("sound"), at)
        self.ribbon.selected = clip.id
        self.commit()
        self.selected(clip.id)
        self.say("Озвучка на ленте" if track else "Озвучка на ленте: рядом было занято, встала в свободное место")

    # --- хромакей и маска --------------------------------------------------------------------
    def shot_of(self, clip):
        """Кадр клипа без дыр: из него берут цвет фона."""
        side = round(max(self.view.width(), self.view.height()))
        image = self.engine.ready(replace(clip, key={}, mask={}), side)
        if image.isNull():
            image = self.sample_of(clip)
        return image

    def set_part(self, ident, part, live=False, **changes):
        """part: "key" или "mask". Пустой вызов без изменений выключает."""
        clip = self.project.get(ident)
        if clip is None or self.project.locked(clip):
            return
        setattr(clip, part, {**getattr(clip, part), **changes} if changes else {})
        if live:
            self.touched()
            self.settle.start()
        else:
            self.commit(False)

    def toggle_key(self, ident, on):
        clip = self.project.get(ident)
        if clip is None:
            return
        self.picking = None
        self.set_part(ident, "key", **({**matte.KEY, "color": matte.backdrop(self.shot_of(clip))} if on else {}))

    def toggle_mask(self, ident, shape):
        """Щелчок по форме включает её, повторный по той же — выключает."""
        clip = self.project.get(ident)
        if clip is None:
            return
        if clip.mask.get("shape") == shape:
            return self.set_part(ident, "mask")
        self.set_part(ident, "mask", **{**matte.MASK, **clip.mask, "shape": shape})

    def pipette(self, ident):
        self.picking = None if self.picking == ident else ident
        self.say("Щёлкни по фону на кадре" if self.picking else "")
        self.view.setCursor(Qt.CrossCursor if self.picking else Qt.ArrowCursor)
        self.props.build(ident)

    def picked_colour(self, at):
        """Щелчок пипеткой по кадру."""
        clip = self.project.get(self.picking)
        self.picking = None
        self.view.setCursor(Qt.ArrowCursor)
        self.say("")
        if clip is None:
            return
        box, image = self.view.box(clip), self.shot_of(clip)
        if image.isNull() or not box.contains(at):
            self.props.build(clip.id)
            return self.say("Щёлкни по самому кадру клипа")
        x = min(image.width() - 1, int((at.x() - box.x()) / box.width() * image.width()))
        y = min(image.height() - 1, int((at.y() - box.y()) / box.height() * image.height()))
        self.set_part(clip.id, "key", color=image.pixelColor(x, y).name().upper())

    # --- переходы ----------------------------------------------------------------------------
    def join_target(self):
        """В какой клип ставить переход: выбранный или ближайший к головке стык."""
        rows = self.project.on("main")[1:]
        own = self.project.get(self.ribbon.selected)
        return own if own in rows else min(rows, key=lambda c: abs(c.start - self.engine.t), default=None)

    def join_asked(self, ident):
        self.ribbon.pick(ident)
        if self.mode == "film":
            self.drawer = False
        self.shelf_asked("trans")

    def set_join(self, key):
        clip = self.join_target()
        if clip is None:
            return self.say("Нужны хотя бы два клипа на ленте")
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        clip.join = key
        if fx.has(key):
            clip.join_dur = fx.long(key)                     # сложному переходу нужно время
        if key:
            clip.anim_in = ""
        self.commit(False)
        self.preview_join(clip)

    def preview_join(self, clip):
        if clip.join:
            self.engine.seek(max(0.0, clip.start - .5))
            self.engine.play()

    def set_join_dur(self, value):
        clip = self.join_target()
        if clip is not None:
            self.tweak(clip.id, "join_dur", value)

    def join_all(self):
        source = self.join_target()
        if source is None or self.project.locked(source):
            return self.say("Дорожка заперта" if source else "Нужны хотя бы два клипа на ленте")
        for clip in self.project.on("main")[1:]:
            clip.join, clip.join_dur = source.join, source.join_dur
        self.commit(False)
        self.say("Переход стоит на всех стыках")

    # --- титры ------------------------------------------------------------------------------------
    # --- настройки с клипа на клип -------------------------------------------------------------------
    def copy_settings(self, ident):
        clip = self.project.get(ident)
        if clip:
            self.copied = copy.deepcopy(clip)
            self.props.build(ident)                          # кнопка «Вставить» оживает
            self.say("Настройки скопировал")

    def paste_settings(self, ident):
        """Вставить на выбранный клип, а если выбрано несколько — на все."""
        if self.copied is None:
            return
        wanted = self.ribbon.group if len(self.ribbon.group) > 1 else [ident]
        done = 0
        for clip in [self.project.get(i) for i in wanted]:
            if clip and not self.project.flag(clip.track, "lock") and transfer(self.copied, clip):
                if clip.kind == "text":
                    self.redraw_title(clip)
                done += 1
        if not done:
            return self.say("Эти настройки сюда не подходят")
        self.commit()
        self.say("Вставил" if done == 1 else f"Вставил на клипов: {done}")

    def redraw_title(self, clip):
        info = titles.render(clip.text or " ", clip.look, self.project.size, shelfstore.cache())
        clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]

    def refresh_titles(self):
        """Картинки надписей под нынешний кадр: их могли почистить из кэша."""
        for clip in self.project.clips:
            if clip.kind == "text" or clip.look.get("made"):
                try:
                    (self.redraw_made if clip.look.get("made") else self.redraw_title)(clip)
                except OSError:
                    self.say("Титры не рисуются: проверь место на диске")
        self.history.now = self.project.to_json() if not self.history.past and not self.history.future else self.history.now

    # --- градиенты и фигуры ------------------------------------------------------------------------
    def add_made(self, spec, x=0.0, y=0.0):
        """Градиент или фигура у головки: на верхней свободной дорожке, под титрами и субтитрами."""
        self.engine.pause()
        try:
            info = made.render(spec, self.project.size, shelfstore.cache())
        except OSError as error:
            return self.say(str(error))
        t = self.project.q(min(self.engine.t, max(0.0, self.project.duration() - .5)))
        open_ = [name for name in ("over", "over2") if not self.project.flag(name, "lock")]
        if not open_:
            return self.say("Верхние дорожки заперты")
        track = next((name for name in open_ if self.project.free_start(name, t, 4.0) == t), open_[0])
        clip = self.project.add(info, track, t, dur=4.0)
        clip.look, clip.x, clip.y = made.clean(spec), x, y
        clip.scale = 1.0 if spec["made"] == "grad" else made.native(info["width"], info["height"], self.project.size)
        clip.anim_in, clip.anim_out, clip.anim_in_dur, clip.anim_out_dur = "fade", "fade", .35, .35
        self.ribbon.selected, self.props.open_ = clip.id, "make"
        self.commit()
        self.selected(clip.id)
        self.engine.seek(clip.start + .6)

    def redraw_made(self, clip):
        info = made.render(clip.look, self.project.size, shelfstore.cache())
        if clip.look.get("made") == "shape" and clip.width and info["width"] != clip.width or info["height"] != clip.height:
            if clip.look.get("made") == "shape" and clip.width:      # растянутое рукой остаётся растянутым
                clip.scale *= made.native(info["width"], info["height"], self.project.size) / made.native(clip.width, clip.height, self.project.size)
        clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]

    def set_make(self, ident, live=False, **changes):
        clip = self.project.get(ident)
        clip.look = made.clean({**clip.look, **changes})
        self.redraw_made(clip)
        if live:
            self.touched()
            return self.settle.start()
        QTimer.singleShot(0, self, lambda: self.commit(False))

    def make_everywhere(self, ident):
        """Растянуть градиент или фигуру на весь ролик."""
        clip = self.project.get(ident)
        others = [c for c in self.project.on(clip.track) if c.id != clip.id]
        end = max((c.end for c in self.project.on("main")), default=self.project.duration())
        if others:
            return self.say("На этой дорожке есть другие клипы: растяни за край вручную")
        clip.start, clip.dur = 0.0, self.project.q(end)
        self.commit()

    def add_title(self, preset="title"):
        self.engine.pause()
        look = titles.look(preset)
        words, came, gone = titles.starts(preset)
        try:
            info = titles.render(words, look, self.project.size, shelfstore.cache())
        except OSError as error:
            return self.say(str(error))
        t = min(self.engine.t, max(0.0, self.project.duration() - .5))
        if self.project.open_track("text") is None:
            return self.say("Дорожки титров заперты")
        track = next((name for name in ("text", "text2") if not self.project.flag(name, "lock") and self.project.free_start(name, t, 3.0) == self.project.q(t)), self.project.open_track("text"))
        clip = self.project.add(info, track, t, dur=3.0)
        clip.text, clip.look, clip.y = words, look, next(p[3] for p in titles.PRESETS if p[0] == preset)
        clip.anim_in, clip.anim_out, clip.anim_in_dur, clip.anim_out_dur = came, gone, 1.2 if came == "typing" else .45, .25
        self.ribbon.selected, self.props.open_ = clip.id, "words"
        self.commit()
        self.selected(clip.id)
        self.engine.seek(clip.start + .6)
        from PySide6.QtWidgets import QPlainTextEdit
        edit = self.props.findChild(QPlainTextEdit)
        if edit:
            edit.setFocus()
            edit.selectAll()

    def typed(self, ident, words):
        clip = self.project.get(ident)
        if clip and clip.text != words:
            clip.text = words[:titles.LIMIT]
            self.redraw_title(clip)
            self.touched()
            self.ribbon.update()
            self.settle.start()

    def set_look(self, ident, live=False, **changes):
        clip = self.project.get(ident)
        clip.look = {**titles.clean(clip.look), **changes, "preset": clip.look.get("preset", "")}
        self.redraw_title(clip)
        if live:
            self.touched()
            return self.settle.start()
        QTimer.singleShot(0, self, lambda: self.commit(False))

    def set_preset(self, ident, preset):
        clip = self.project.get(ident)
        clip.look = titles.look(preset)
        self.redraw_title(clip)
        QTimer.singleShot(0, self, lambda: self.commit(False))

    # --- речь, субтитры и ритм ----------------------------------------------------------------------
    def set_captions(self, live=False, **changes):
        look = captions.preset(changes["style"]) if "style" in changes else {}     # стиль приносит весь свой вид
        self.project.captions = {**captions.state(self.project), **look, **changes}
        if live:
            self.touched()
            return self.settle.start()
        QTimer.singleShot(0, self, lambda: self.commit(False))

    def voices(self):
        """Файлы с голосом, которые ещё не слушали: видео со звуком, а без них — звук."""
        rows = [c for c in self.project.clips if c.sound or c.kind == "audio"]
        video = [c.path for c in rows if c.kind == "video"]
        return list(dict.fromkeys(p for p in (video or [c.path for c in rows]) if p not in self.project.speech))

    def listen(self, then=None):
        """Расслышать речь. Модели скачиваются сами, один раз."""
        paths = self.voices()
        if not paths:
            return self.say("На ленте нет клипа со звуком" if not self.project.words() else "Речь уже расслышал")
        from ..analysis import words as talk
        from ..llm import store as shop
        folder = self.box.host.settings.get("llm_folder") or None

        def run(say, stop):
            from . import speech
            models, found = shop.Store(folder), {}
            for key in talk.missing(models, "ru"):
                models.download(key, lambda share, line: say(share * .3, "Скачиваю модель речи"), stop)
            for n, path in enumerate(paths):
                found[path] = speech.words(path, models, "auto", lambda share, words: say((n + share) / len(paths), words), stop)
            return found

        def ready(found):
            terms = self.box.host.settings.get("cut_vocab") or ""                   # словарь названий
            for rows in found.values():
                rows[:] = vocab.apply(rows, terms)[0]
            known = self.box.host.settings.get("cut_words") or {}        # что уже поправляли «везде и дальше»
            if known:
                for rows in found.values():
                    rows[:] = [[swap(w, known[core(w)]) if core(w) in known else w, a, b] for w, a, b in rows]
            self.project.speech.update(found)
            self.commit(False)
            self.say(f"Расслышал слов: {sum(map(len, found.values()))}")
            if then:
                then()
        self.work_on("speech", "Слушаю речь", run, ready)

    def captions_studio(self):
        """Окно со всеми настройками субтитров."""
        if self.sheet is None:
            self.engine.pause()
            self.sheet = Captions(self)
            self.sheet.open()

    def tighten(self):
        if self.project.flag("main", "lock"):
            return self.say("Главная дорожка заперта")
        places, seconds = self.project.tighten()
        if not places:
            return self.say("Пауз и «эм» больше нет")
        self.commit()
        self.say(f"Убрал мест: {places}, ролик короче на {seconds:.1f} с".replace(".", ",", 1))

    def fix_word(self, at, old, new, always):
        """Исправить слово в расшифровке; always — везде в проекте и в следующих расшифровках."""
        count = self.project.rename(at, new, always)
        if not count:
            return
        if always and core(old) != core(new):
            known = dict(self.box.host.settings.get("cut_words") or {})
            known[core(old)] = new.strip()
            self.box.host.settings["cut_words"] = known
            from ..store import save_settings
            save_settings(self.box.host.settings)
        self.commit()
        self.say("Исправил" if count == 1 else f"Исправил слов: {count}")

    def cut_words(self, a, b):
        if self.project.flag("main", "lock"):
            return self.say("Главная дорожка заперта")
        self.engine.pause()
        self.project.ripple(a, b)
        self.commit()
        self.engine.seek(a)

    def find_beats(self):
        paths = [c.path for c in self.project.clips if self.project.music(c) and c.path not in self.project.beats]
        if not paths:
            return self.say("Сначала добавь музыку")

        def run(say, stop):
            from . import speech
            return {path: speech.beats(path, lambda share, words="": say(share, words or "Слушаю ритм"), stop) for path in dict.fromkeys(paths)}

        def ready(found):
            self.project.beats.update(found)
            self.commit(False)
            self.say(f"Нашёл долей: {len(self.project.beat_times())}")
        self.work_on("beats", "Слушаю ритм", run, ready)

    def to_beat(self):
        moved = self.project.to_beat()
        self.commit()
        self.say(f"Переехало стыков: {moved}" if moved else "Все стыки уже на долях")

    def duck(self):
        """Музыка тише там, где говорят: режем её на куски по фразам."""
        words = self.project.words()
        if not words:
            return self.listen(self.duck)
        phrases = []
        for _, a, b in words:
            if phrases and a - phrases[-1][1] < 1.2:
                phrases[-1][1] = b
            else:
                phrases.append([a, b])
        count = 0
        for a, b in phrases:
            for edge in (a - .25, b + .3):
                for clip in [c for c in self.project.clips if self.project.music(c) and c.covers(edge)]:
                    self.project.split(clip.id, edge)
            for clip in self.project.clips:
                if self.project.music(clip) and not self.project.locked(clip) and clip.start >= a - .32 and clip.end <= b + .37 and clip.volume > .3:
                    clip.volume = round(clip.volume * .3, 3)
                    count += 1
        self.commit()
        self.say(f"Приглушил под фразами: {count}" if count else "Музыка под речью уже тихая")

    # --- фоновые дела ------------------------------------------------------------------------------------
    def work_on(self, name, words, run, ready):
        if name in self.busy_:
            return self.say("Уже делаю, подожди немного")
        stop = threading.Event()
        self.busy_[name] = 0.0, words
        self.waiting = {**getattr(self, "waiting", {}), name: (ready, stop)}
        self.message = ""

        def work():
            try:
                self.signals.done.emit(name, run(lambda share, line: self.signals.task.emit(name, float(share or 0), str(line)), stop.is_set), "")
            except Exception as error:
                known = isinstance(error, convert.Failed) or type(error).__name__ in ("Failed", "NoSpace")
                self.signals.done.emit(name, None, str(error) if known else "" if type(error).__name__ == "Cancelled" else f"сбой: {type(error).__name__}")
        threading.Thread(target=work, daemon=True).start()
        self.update()

    def task_step(self, name, share, words):
        if name in self.busy_:
            self.busy_[name] = share, words
            self.update()

    def task_done(self, name, result, error):
        self.busy_.pop(name, None)
        ready, stop = self.waiting.pop(name, (None, None))
        if error:
            self.say(error[:1].upper() + error[1:])
        elif result is not None and ready and not stop.is_set():
            ready(result)
        self.update()

    def on_progress(self, share, caption):
        """Ролик собирается: ход виден в капсуле, в шапке и в островке задач."""
        if self.work.running:
            self.pill.set(share)
            self.update()

    def on_finished(self, result, error, stopped):
        made = list(result or [])
        self.pill.finish(bool(made) and not error and not stopped)
        self.outputs = made
        if made:
            stats.track("tool.editor")
            self.say("Готово: " + (os.path.basename(made[0]) if len(made) == 1 else f"роликов {len(made)}, {os.path.basename(os.path.dirname(made[0]))}"))
        elif error:
            stats.track("tool.fail")
            self.say(error[:1].upper() + error[1:])
        elif stopped:
            self.say("Остановил")

    # --- готовый ролик -----------------------------------------------------------------------------------------
    def export_clicked(self):
        if self.work.running:
            return self.work.cancel()
        if not self.project.clips:
            return self.say("На ленте пусто")
        if self.sheet is None:
            self.engine.pause()
            self.sheet = Export(self)
            self.sheet.open()

    def file_name(self):
        name = "".join(c for c in (self.one["name"] or shelfstore.title(self.one)) if c.isalnum() or c in " ._-").strip()
        return name or "Ролик"

    def make(self, target, quality="normal", every=False, part=None, name=None, size=None, fps=None, extras=(), box=None, **coding):
        """Собрать ролик. Пока он собирается, монтировать можно дальше."""
        self.engine.pause()
        self.settle.stop()
        self.commit(False, False)
        self.refresh_titles()
        whole = self.project.slice(*part) if part else self.project
        snapshot, name, cache = whole.to_json(), name or self.file_name(), shelfstore.cache()
        extras, at = set(extras), max(0.0, self.engine.t - (part[0] if part else 0.0))

        def run(say, stop):
            made, formats = [], [f for f, _, _ in FRAMES] if every else [None]
            for n, fmt in enumerate(formats):
                project = Project.from_json(snapshot)
                ext = "." + box if box else {"prores": ".mov", "gif": ".gif"}.get(quality, ".mp4")
                out = target if target.lower().endswith(ext) else target + ext
                if fps:
                    project.fps = fps
                if fmt:
                    project.fmt = fmt
                if size:                                    # другое разрешение: та же форма кадра, другие точки
                    project.fmt = own_key(*sized(project.size, min(size)))
                if fmt or size:
                    for clip in project.clips:
                        if clip.kind == "text":
                            info = titles.render(clip.text or " ", clip.look, project.size, cache)
                            clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]
                        elif clip.look.get("made"):
                            info = made.render(clip.look, project.size, cache)
                            clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]
                            if clip.look["made"] == "grad":
                                clip.scale = 1.0
                        elif clip.track == "main" and fmt:
                            clip.fill = True                    # чужой формат: кадр заполняем, полос по краям не будет
                if fmt:
                    out = convert.free_path(target, f"{name} {fmt.replace(':', 'x')}", ext[1:])
                try:
                    export.render(project, out, quality, lambda share: say((n + share) / len(formats), "Собираю ролик"), stop, **coding)
                except pdfmaker.Cancelled:
                    raise toolwork.Cancelled() from None
                except convert.Failed as problem:
                    raise toolwork.Failed(str(problem)) from None
                made.append(out)
                if not n:
                    export.extras(project, out, extras, at, stop)
            return made

        self.work.start(run)
        self.pill.start()
        self.lay()

    def export_srt(self):
        path, _ = QFileDialog.getSaveFileName(self, "Куда сохранить субтитры", convert.free_path(self.home(), self.file_name(), "srt"), "Субтитры (*.srt)")
        if path:
            self.write_file(path, captions.srt(self.project), "Субтитры сохранены")

    def export_project(self):
        path, _ = QFileDialog.getSaveFileName(self, "Куда сохранить проект", os.path.join(self.home(), self.file_name() + shelfstore.EXT), f"Проект Cut (*{shelfstore.EXT})")
        if path:
            self.write_file(path, shelfstore.pack(self.one), "Проект сохранён")

    def write_file(self, path, words, done):
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write(words)
            self.say(done)
        except OSError:
            self.say("Не сохранилось: проверь папку и место на диске")

    # --- меню ---------------------------------------------------------------------------------------------------
    def clip_menu(self, ident, at):
        clip = self.project.get(ident)
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        many = len(self.ribbon.chosen_ids())
        paste = [("Вставить у головки, Ctrl+V", self.do_paste, sign("cut:plus"))] if self.clipboard else []
        if many > 1:
            rows = [(f"Копировать ({many}), Ctrl+C", self.do_clip_copy, sign("cut:copy")), ("Вырезать, Ctrl+X", self.do_cut, sign("cut:split")), *paste,
                    ("Копии рядом, Ctrl+D", self.do_copy, sign("cut:copy")), (f"Удалить ({many})", self.do_delete, sign("cut:bin"))]
        else:
            rows = [("Разрезать у головки", self.do_split, sign("cut:split")), ("Копировать, Ctrl+C", self.do_clip_copy, sign("cut:copy")), *paste, ("Копия рядом", self.do_copy, sign("cut:copy"))]
            if clip.kind not in ("audio", "adjust"):
                rows.append(("Ключевой кадр, D", self.do_key, sign("cut:key")))
            if clip.kind not in ("text", "adjust"):
                rows.append(("Найти файл…" if clip.path in self.gone else "Заменить файл…", lambda: self.replace_file(ident), sign("cut:folder")))
            if clip.kind == "video" and clip.sound:
                rows.append(("Звук отдельной дорожкой", lambda: self.detach(ident), sign("vol")))
            if clip.track == "main":
                rows.append(("Поверх других", lambda: self.lift(ident), sign("cut:image")))
            rows.append(("Удалить и сомкнуть" if clip.track == "main" else "Удалить", self.do_delete, sign("cut:bin")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def lane_menu(self, track, at):
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        flag = lambda name: self.project.flag(track, name)

        def row(name, on, off, icon):
            return off if flag(name) else on, lambda: self.turn_flag(track, name), sign("ok" if flag(name) else icon)
        rows = []
        if sort(track) != "text":
            rows.append(row("mute", "Выключить звук дорожки", "Звук выключен, вернуть", "cut:mute"))
        if sort(track) != "sound":
            rows.append(row("hide", "Скрыть дорожку", "Дорожка скрыта, показать", "cut:hidden"))
        rows.append(row("lock", "Запереть дорожку", "Заперта, отпереть", "cut:lock"))
        if self.clipboard:
            rows.append(("Вставить у головки, Ctrl+V", self.do_paste, sign("cut:plus")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def turn_flag(self, track, name):
        self.engine.pause()
        self.project.set_flag(track, name, not self.project.flag(track, name))
        self.commit()

    def replace_file(self, ident):
        """Другой файл в тот же клип. Пропавший меняется сразу во всех клипах, соседи по папке находятся сами."""
        clip = self.project.get(ident)
        if clip is None or clip.kind in ("text", "adjust"):
            return
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        lost = clip.path in self.gone
        types = convert.AUDIO_TYPES if clip.kind == "audio" else [t for t in FILES if t not in convert.AUDIO_TYPES and t != shelfstore.EXT]
        path, _ = QFileDialog.getOpenFileName(self, "Найти файл" if lost else "Заменить файл", self.home(), "Материалы (" + " ".join("*" + e for e in types) + ")")
        if not path:
            return
        self.engine.pause()
        old, cache, project = clip.path, shelfstore.cache(), self.project
        others = [p for p in self.gone if p != old] if lost else []

        def run(say, stop):
            found = [(old, media.probe(path, cache))]
            for other in others:
                beside = os.path.join(os.path.dirname(path), os.path.basename(other))
                if os.path.isfile(beside):
                    try:
                        found.append((other, media.probe(beside, cache)))
                    except Exception:
                        journal.note()                                    # этот найдёт руками
            return found

        def ready(found):
            if self.project is not project:
                return
            moved = 0
            for was, info in found:
                target = self.project.get(ident) if was == old else next((c for c in self.project.clips if c.path == was), None)
                if target is None:
                    continue
                count = self.project.replace(target.id, info, lost)
                if not count:
                    self.say("Этот файл сюда не подходит" if not self.project.locked(target) else "Дорожка заперта")
                    continue
                moved += count
                self.library[info["path"]] = info
                if lost and not any(c.path == was for c in self.project.clips):
                    self.library.pop(was, None)
                self.draw_art(info)
            if moved:
                self.commit()
                if self.shelf.key == "film":
                    self.shelf.build()
        self.work_on("replace", "Читаю файл", run, ready)

    def lift(self, ident):
        """С главной дорожки на слой поверх."""
        if len(self.project.on("main")) < 2:
            return self.say("На главной дорожке должен остаться хотя бы один клип")
        clip = self.project.get(ident)
        if self.project.locked(clip):
            return self.say("Дорожка заперта")
        if self.project.lift(ident) is None:
            return self.say("На дорожках поверх в этом месте занято")
        self.ribbon.selected = ident
        self.commit()

    def format_menu(self, at):
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        rows = [(f"{name}, {FORMATS[key][0]}×{FORMATS[key][1]}", lambda key=key: self.set_format(key), sign("ok" if key == self.project.fmt else "cut:crop")) for key, name, _ in FRAMES]
        mine = own_size(self.project.fmt)
        rows.append(("Параметры ролика…" + (" {}×{}".format(*mine) if mine else ""), self.settings_window, sign("ok" if mine else "edit")))
        rows.append(("Переименовать", self.rename, sign("edit")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def rename(self):
        from ..viewers import sheet
        with modal():
            words, ok = sheet.text(self, "Как назвать ролик", "Имя", self.one["name"] or shelfstore.title(self.one))
        if ok:
            self.one["name"] = words.strip()[:60]
            self.saver.start()
            self.update()

    def settings_window(self):
        """Параметры открытого ролика: то же окно, что и при создании."""
        now = self.project
        if self.sheet is None:
            self.engine.pause()
            start = {"name": self.one["name"], "fmt": now.fmt, "fps": now.fps, "rate": now.rate, "back": now.back}
            self.sheet = newproject.Setup(self, start, False, self.apply_setup)
            self.sheet.open()

    def apply_setup(self, made):
        self.keep_setup(made)
        self.engine.pause()
        self.one["name"] = made["name"]
        self.project.set_fps(made["fps"])
        self.project.rate, self.project.back = made["rate"], made["back"]
        resized, self.project.fmt = made["fmt"] != self.project.fmt, made["fmt"]
        if resized:
            self.refresh_titles()
        self.engine.t = self.project.q(self.engine.t)
        self.commit()
        self.lay()
        self.view.update()
        self.update()

    def set_format(self, key):
        if key != self.project.fmt:
            self.project.fmt = key
            self.refresh_titles()
            self.commit()
            self.lay()

    def mousePressEvent(self, event):
        if not self.starting and event.position().y() < TOP + 44 and SIDE + 50 < event.position().x() < self.modes.x() - 8:
            return self.format_menu(event.globalPosition().toPoint() + QPoint(-20, 14))
        self.setFocus()
        super().mousePressEvent(event)

    # --- клавиши ----------------------------------------------------------------------------------------------------
    def keyPressEvent(self, event):
        if self.starting:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key_F11 and self.project.clips:
            return self.full_asked()
        key, code, mods = letter(event), event.key(), event.modifiers()
        shift, ctrl = bool(mods & Qt.ShiftModifier), bool(mods & Qt.ControlModifier)
        if ctrl:
            action = {"Z": self.do_redo if shift else self.do_undo, "Y": self.do_redo, "D": self.do_copy, "E": self.export_clicked, "S": self.export_project,
                      "C": self.do_clip_copy, "X": self.do_cut, "V": self.do_paste, "A": self.do_all}.get(key)
        elif code == Qt.Key_Space or key == "K":
            action = self.do_play
        elif key == "L":
            action = lambda: self.engine.play(2.0 if self.engine.playing else 1.0)
        elif key == "J":
            action = lambda: self.scrub(self.engine.t - 1)
        elif code in (Qt.Key_Delete, Qt.Key_Backspace):
            action = self.do_delete
        elif code in (Qt.Key_Left, Qt.Key_Right):
            action = lambda: self.scrub(self.engine.t + (1.0 if shift else 1 / self.project.fps) * (1 if code == Qt.Key_Right else -1))
        elif code in (Qt.Key_Up, Qt.Key_Down):
            action = lambda: self.jump(1 if code == Qt.Key_Down else -1)
        elif code == Qt.Key_Home:
            action = self.do_home
        elif code == Qt.Key_End:
            action = self.do_end
        elif code == Qt.Key_Escape and self.ribbon.selected is not None:
            action = lambda: self.pick(None)
        else:
            action = {"S": self.do_split, "Q": lambda: self.trim_here("a"), "W": lambda: self.trim_here("b"), "M": self.marker, "F": self.do_freeze, "N": self.do_magnet, "G": self.do_zones, "T": self.add_title,
                      "D": self.do_key, "I": self.do_in, "O": self.do_out}.get(key)
        if action:
            action()
            for bar in (self.look_bar, self.play_bar):
                bar.update()
        else:
            super().keyPressEvent(event)

    def jump(self, way):
        t = self.engine.t
        points = [p for p in {*self.project.joints(), *(m[0] for m in self.project.markers)} if (p - t) * way > .5 / self.project.fps]
        if points:
            self.scrub(min(points) if way > 0 else max(points))

    def trim_here(self, edge):
        """Q и W: отрезать клип до головки или после неё, лента смыкается."""
        clip, t = self.project.at("main", self.engine.t), self.engine.t
        if clip is None:
            return
        if self.project.locked(clip):
            return self.say("Главная дорожка заперта")
        self.project.ripple(clip.start, t) if edge == "a" else self.project.ripple(t, clip.end)
        self.commit()
        self.scrub(clip.start if edge == "a" else t)

    def marker(self):
        self.project.mark(self.engine.t)
        self.commit(False, False)

    # --- как живёт страница ---------------------------------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.take([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()], ("main", 0.0) if self.starting else None)

    def add(self, paths):
        """Файлы принесли из другого раздела или с витрины: сразу на ленту."""
        self.take(list(paths), ("main", self.project.duration() if not self.starting else 0.0))

    def clear(self):
        pass

    def browse(self):
        self.choose_files()

    def loaded(self):
        return False

    def escape(self):
        """«Назад» из монтажа — к проектам, оттуда — на витрину."""
        if getattr(self, "sheet", None) is not None:
            self.sheet.leave()
            return True
        if self.starting:
            return False
        if self.stage is not None:
            self.stage.leave(True)
        self.engine.pause()
        self.saver.stop()
        self.store()
        self.engine.close()
        self.show_start(True)
        return True

    def refresh(self):
        super().refresh()
        if self.starting:
            self.start.refresh()

    def retheme(self):
        super().retheme()
        if not self.starting:
            self.after()

    def hideEvent(self, event):
        if not event.spontaneous() and getattr(self, "stage", None) is not None:
            self.stage.leave(True)                          # ушли из монтажа: второе окно не висит само по себе
        if hasattr(self, "engine"):
            self.voice_stop()
            self.engine.pause()
        super().hideEvent(event)

    def shutdown(self):
        if self.stage is not None:
            self.stage.leave(True)
        self.work.cancel()
        self.voice_stop(False)
        if getattr(self, "finder", None) is not None:
            self.finder.leave()
        for _, stop in getattr(self, "waiting", {}).values():
            stop.set()
        self.saver.stop()
        self.settle.stop()
        if not self.starting:
            self.store()
        self.engine.close()


strict(Bar, Views, Grip, Start, Zoom, also=("paint_flat",))
strict(CutPage, also=("lay",))
