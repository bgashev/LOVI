"""Экран нот: «Партитура» и «Клавиши», правка нот, прослушивание и выгрузка в PDF с предпросмотром."""
import copy
import os
import threading
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QEasingCurve, QElapsedTimer, QPropertyAnimation, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import store, toolwork, voice
from ..llm.sure import Ask
from . import backing, model, rechord, songnet, transcribe
from ..studio import face, card, sheet, text
from ..toolparts import painter
from ..viewers.stage import Fader
from ..voiceparts import Segments, cool
from ..widgets import T, Segmented, button, label, restyle
from .apart import listen
from .cosmos import Layers
from .icons import IconButton
from .pulse import Metronome
from .score import arrange, bows, edit, engrave, musicxml, piano, strings, styles
from .stems import StemPlayer
from .score.timing import Timing
from .stage import Fall, NoteCard, Side, SongMap

RATES = (1.0, .85, .7, .5)
LOCK = threading.Lock()     # разбор меняет одна работа за раз


def split_name(path):
    """«Исполнитель - Песня.mp3» → (название, исполнитель)."""
    stem = os.path.splitext(os.path.basename(path or ""))[0].replace("_", " ").strip()
    artist, sep, title = stem.partition(" - ")
    return (title.strip(), artist.strip()) if sep and title.strip() else (stem, "")


def build(result, level, options, progress=lambda *_: None, cancelled=lambda: False, how=None):
    """Партитура, листы и шкала времени для одного уровня. Звук делается отдельно, см. ScoreView.sound."""
    progress(.2, "Выстраиваю гармонию")
    score = arrange.arrange(result, level, **(how or {}))
    if not score.measures:
        raise toolwork.Failed("в разборе нет ни одного аккорда")
    if cancelled():
        raise toolwork.Cancelled()
    progress(.5, "Раскладываю ноты по листам")
    pages = engrave.layout(musicxml.write(score), options)
    progress(1.0, "Готово")
    return {"score": score, "pages": pages, "timing": Timing(score)}


def picture(page, number, total, options, width, ratio):
    """Лист как картинка шириной width (с учётом плотности экрана)."""
    high = width * page.height / page.width
    image = QImage(int(width * ratio), int(high * ratio), QImage.Format_RGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    engrave.paint(p, page, number, total, options, QRectF(0, 0, image.width(), image.height()))
    p.end()
    made = QPixmap.fromImage(image)
    made.setDevicePixelRatio(ratio)
    return made


def ink(p, box, color):
    """Перекрасить чёрное в color: белая бумага вокруг остаётся белой."""
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    p.fillRect(box, QColor(color))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


class Route:
    """Где на листах лежит каждая доля: по нему идёт бегунок."""

    def __init__(self, pages, timing):
        self.bars, self.heads, self.names, self.timing = {}, {}, {}, timing
        for number, page in enumerate(pages):
            for index, box in page.measures:
                self.bars[index] = (number, box)
            for name, box in (page.notes or {}).items():
                self.heads[name] = (number, box)
        self.owner = {name: note for note in timing.notes for name in note[4]}
        spots = {}
        for start, _, _, _, names, _ in timing.notes:
            if names[0] in self.heads:
                index = timing.measure(start)
                spots.setdefault(index, {}).setdefault(start, []).append(self.heads[names[0]][1].center().x())
        self.spots = {index: sorted((q, min(xs)) for q, xs in found.items()) for index, found in spots.items()}

    def place(self, q):
        """(номер листа, x, прямоугольник такта, номер такта) или None."""
        index = self.timing.measure(q)
        if index not in self.bars or q < 0 or q > self.timing.total:
            return None
        number, box = self.bars[index]
        first, last = self.timing.starts[index], self.timing.starts[index] + self.timing.sizes[index]
        points = self.spots.get(index) or [(first, box.x() + box.width() * .2)]
        if points[0][0] > first:
            points = [(first, box.x() + (points[0][1] - box.x()) * .4), *points]
        points = [*points, (last, box.right())]
        for (a, x), (b, x2) in zip(points, points[1:]):
            if q <= b:
                return number, x + (x2 - x) * max(0.0, (q - a) / max(1e-6, b - a)), box, index
        return number, box.right(), box, index

    def system(self, index):
        """(номер листа, прямоугольник строки) — все такты, что стоят на одной строке с этим."""
        number, box = self.bars[index]
        line = QRectF(box)
        for page, other in self.bars.values():
            if page == number and abs(other.center().y() - box.center().y()) < box.height() * .5:
                line = line.united(other)
        return number, line


def playhead(p, x, top, high):
    shade = QColor(T["ac"])
    shade.setAlpha(38)
    p.setPen(Qt.NoPen)
    p.setBrush(shade)
    p.drawRoundedRect(QRectF(x - 13, top, 26, high), 13, 13)
    shade.setAlpha(190)
    p.setBrush(shade)
    p.drawRoundedRect(QRectF(x - 1, top + 8, 2, high - 16), 1, 1)


class Sheets(QWidget):
    """Листы один под другим. По нотам идёт бегунок, звучащие ноты окрашены, по ноте можно щёлкнуть."""
    picked = Signal(int)
    touched = Signal(str)
    GAP = 18

    def __init__(self):
        super().__init__()
        self.pages, self.options, self.cache = [], engrave.Options(), {}
        self.route, self.q, self.chosen = None, -1.0, []
        self.setMouseTracking(True)
        self.setAccessibleName("Ноты")

    def show_pages(self, pages, options, timing=None):
        self.pages, self.options, self.cache, self.chosen = pages, options, {}, []
        self.route = Route(pages, timing) if timing else None
        self.q = -1.0
        self.fit(self.width())

    def follow(self, q):
        self.q = q
        self.update()

    def paper(self, width):
        landscape = self.options.landscape
        return max(320, min(width - 12, 1120 if landscape else 960))

    def fit(self, width):
        if self.pages:
            wide = self.paper(width)
            self.setFixedHeight(int(sum(wide * p.height / p.width + self.GAP for p in self.pages)) + 8)
        self.update()

    def rects(self):
        wide, y = self.paper(self.width()), 4.0
        out = []
        for page in self.pages:
            high = wide * page.height / page.width
            out.append(QRectF((self.width() - wide) / 2, y, wide, high))
            y += high + self.GAP
        return out

    def shown(self, number, box):
        """Прямоугольник листа → на экране."""
        rect, page = self.rects()[number], self.pages[number]
        k = rect.width() / page.width
        return QRectF(rect.x() + box.x() * k, rect.y() + box.y() * k, box.width() * k, box.height() * k)

    def line_rect(self, index):
        """Где на экране строка с этим тактом."""
        if not self.route or index not in self.route.bars:
            return None
        return self.shown(*self.route.system(index)).adjusted(0, -34, 0, 26)

    def note_rect(self, name):
        return self.shown(*self.route.heads[name]) if self.route and name in self.route.heads else None

    def resizeEvent(self, event):
        if event.oldSize().width() != event.size().width():
            self.cache = {}
            self.fit(event.size().width())

    def note_at(self, point):
        if self.route:
            for number, rect in enumerate(self.rects()):
                if rect.contains(point):
                    near = [(name, self.shown(number, box).adjusted(-4, -3, 4, 3))
                            for name, box in (self.pages[number].notes or {}).items()]
                    found = [(abs(box.center().y() - point.y()), name) for name, box in near if box.contains(point)]
                    return min(found)[1] if found else ""
        return ""

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.note_at(event.position()) else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        point = event.position()
        name = self.note_at(point)
        if name:
            return self.touched.emit(name)
        for number, page in enumerate(self.pages):
            for index, box in page.measures:
                spot = self.shown(number, box)
                if spot.adjusted(0, -34, 0, 26).contains(point):
                    return self.picked.emit(index)
        self.touched.emit("")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        seen = QRectF(event.rect())
        for number, (page, rect) in enumerate(zip(self.pages, self.rects())):
            if not rect.intersects(seen):
                continue
            key = (number, int(rect.width()))
            if key not in self.cache:
                self.cache[key] = picture(page, number, len(self.pages), self.options,
                                          rect.width(), self.devicePixelRatioF())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 22))
            p.drawRoundedRect(rect.translated(0, 3), 18, 18)
            # сдвигаем рисовальщик, а не кисть: при масштабе экрана 125 % сдвиг кисти умножается
            # на масштаб, и лист уезжает из-под бегунка
            p.save()
            p.translate(rect.topLeft())
            p.setBrush(QBrush(self.cache[key]))
            p.drawRoundedRect(QRectF(0, 0, rect.width(), rect.height()), 18, 18)
            p.restore()
        if self.route:
            for note in self.route.timing.sounding(self.q) if self.q >= 0 else ():
                self.tint(p, note[4], "#E2401C")
            self.tint(p, self.chosen, "#2F6FA8")
            place = self.route.place(self.q)
            if place:
                number, x, box, _ = place
                spot = self.shown(number, QRectF(x, box.y(), 0, box.height()))
                playhead(p, spot.x(), spot.y() - 12, spot.height() + 24)
        p.end()

    def tint(self, p, names, color):
        for name in names:
            box = self.note_rect(name)
            if box:
                ink(p, box, color)


class LinePeek(QWidget):
    """Одна строка нот над клавишами: та, что звучит сейчас."""

    def __init__(self, parent):
        super().__init__(parent)
        self.sheets, self.cache = None, {}
        self.setAccessibleName("Строка нот")

    def wanted(self, width):
        """Какой высоты нужна полоска при такой ширине."""
        found = self.system()
        return int(min(156, max(96, found[1].height() * width / found[1].width()))) if found else 0

    def system(self):
        route = self.sheets.route if self.sheets else None
        if not route or not route.bars:
            return None
        index = route.timing.measure(max(0.0, self.sheets.q))
        if index not in route.bars:
            index = min(route.bars)
        number, box = route.system(index)
        page = self.sheets.pages[number]
        side, above = page.width * .02, box.height() * .46
        return number, QRectF(box.x() - side, box.y() - above, box.width() + 2 * side, box.height() + above * 1.4)

    def paintEvent(self, _):
        found = self.system()
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        if not found:
            return
        number, box = found
        page, route = self.sheets.pages[number], self.sheets.route
        k = min((self.width() - 16) / box.width(), self.height() / box.height())
        key = (id(page), round(k, 4))
        if key not in self.cache:
            self.cache = {key: picture(page, number, len(self.sheets.pages), self.sheets.options,
                                       page.width * k, self.devicePixelRatioF())}
        left, top = (self.width() - box.width() * k) / 2, (self.height() - box.height() * k) / 2
        p.save()
        p.setClipRect(QRectF(left, max(4, top), box.width() * k, min(self.height() - 8, box.height() * k)))
        p.translate(left - box.x() * k, top - box.y() * k)
        p.drawPixmap(0, 0, self.cache[key])
        q = self.sheets.q
        for note in route.timing.sounding(q) if q >= 0 else ():
            for name in note[4]:
                if route.heads.get(name, (-1,))[0] == number:
                    head = route.heads[name][1]
                    ink(p, QRectF(head.x() * k, head.y() * k, head.width() * k, head.height() * k), "#E2401C")
        place = route.place(q)
        if place and place[0] == number:
            playhead(p, place[1] * k, place[2].y() * k - 10, place[2].height() * k + 20)
        p.restore()


class HowCard(QWidget):
    """Настройки уровня: всплывают под кнопкой, чтобы не отнимать место у листа."""

    def __init__(self, parent):
        super().__init__(parent)
        self.rows, self.line = [], ""
        self.hide()

    def show_rows(self, rows, line, right, top):
        for _, item in self.rows:
            item.hide()
        self.rows, self.line = rows, line
        wide = max(item.width() for _, item in rows) + 32
        y = 14
        for _, item in rows:
            item.setParent(self)
            item.move(16, y + 18)
            item.show()
            y += 30 + max(36, item.height())
        self.setGeometry(int(right - wide), top, wide, y + (36 if line else 4))
        self.show()
        self.raise_()

    def show_faders(self, items):
        """Вместо строк настроек — ползунки: подпись у них своя."""
        for _, item in self.rows:
            item.hide()
        self.rows, self.line = [("", item) for item in items], ""
        y = 16
        for item in items:
            item.setParent(self)
            item.move(20, y)
            item.show()
            y += 60
        self.resize(items[0].width() + 40, y - 2)
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 20)
        y, align = 12, Qt.AlignLeft | Qt.AlignVCenter
        for title, _ in self.rows:
            text(p, QRectF(18, y, self.width() - 36, 16), title, 11, T["mu"], 600, align=align)
            y += 66
        if self.line:
            p.setFont(face(11, 500))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(18, y - 2, self.width() - 36, 34), align | Qt.TextWordWrap, self.line)


class Seats(QWidget):
    """Сколько человек на каждой струнной партии: пять столбиков «− 2 +»."""
    changed = Signal(object)
    CELL = 96

    def __init__(self, band):
        super().__init__()
        self.band, self.hot = dict(band), None
        self.setFixedSize(self.CELL * len(strings.ORDER), 62)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Сколько струнных инструментов")

    def show_band(self, band):
        self.band = dict(band)
        self.update()

    def spot(self, x):
        """(партия, -1 или 1) под мышкой."""
        n = max(0, min(len(strings.ORDER) - 1, int(x // self.CELL)))
        return strings.ORDER[n], -1 if x - n * self.CELL < self.CELL / 2 else 1

    def mousePressEvent(self, event):
        key, way = self.spot(event.position().x())
        self.shift(key, way)

    mouseDoubleClickEvent = mousePressEvent

    def wheelEvent(self, event):
        self.shift(self.spot(event.position().x())[0], 1 if event.angleDelta().y() > 0 else -1)
        event.accept()

    def shift(self, key, way):
        band = strings.band_of({**self.band, key: self.band[key] + way})
        if band != self.band:
            self.band = band
            self.update()
            self.changed.emit(dict(band))

    def mouseMoveEvent(self, event):
        hot = self.spot(event.position().x())
        if hot != self.hot:
            self.hot = hot
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        names = {"violin1": "Скрипки I", "violin2": "Скрипки II", "viola": "Альты", "cello": "Виолончели", "bass": "Контрабас"}
        for n, key in enumerate(strings.ORDER):
            x, count = n * self.CELL, self.band[key]
            box = QRectF(x + 3, 0, self.CELL - 6, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 14, 14)
            text(p, box, str(count), 15, T["fg"] if count else T["mu"], 800)
            for way, sign in ((-1, "−"), (1, "+")):
                able = count > 0 if way < 0 else count < strings.MOST[key]
                side = QRectF(box.left() if way < 0 else box.right() - 30, 0, 30, 36)
                text(p, side, sign, 16, T["ac"] if self.hot == (key, way) and able else T["fg"] if able else T["line"], 700)
            text(p, QRectF(x, 40, self.CELL, 18), names[key], 11, T["mu"], 600)


class ScoreView(QWidget):
    """Живёт внутри «Анализа звука»: лист с карточкой «Сейчас» или падающие клавиши.

    Своё время экран считает в секундах записи (moment): по ним сходятся запись, рояль и лист."""
    built = Signal(int, int, object, str)
    stepped = Signal(float, str)
    staged = Signal(object)
    sounded = Signal(int, object, object, str)
    preparing = Signal(int, object, str)
    toned = Signal(str)
    closed = Signal()
    changed = Signal()              # ноты поправлены: разбор пора сохранить
    opened = Signal(object)         # аккорд, который хотят посмотреть в разборе

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        kept = store.load_settings()
        self.look = "keys" if kept.get("notes_view") == "keys" else "sheet"
        level = kept.get("notes_level")
        self.result, self.level, self.token, self.made = None, arrange.level_of(level), 0, {}
        self.busy = self.keep = self.choosing = self.hall_wait = False
        self.stage = None
        self.who = {}                                # песня → кто поёт на сцене, если поправили сами
        self.tuned = 0          # сколько долей поправили ноты: пульту пора перерисовать аккорды
        self.title, self.artist = "", ""
        self.moment, self.loop, self.rate, self.source = 0.0, None, 1.0, "piano"
        self.sounds, self.key, self.pending, self.anchor = {}, None, None, None
        self.steps, self.origin, self.line_now = [], None, None
        self.player = StemPlayer(self)
        self.waves = {}         # готовые дорожки: рояль, голос, струнные
        self.player.mediaStatusChanged.connect(self.media)
        self.single, self.single_out = QMediaPlayer(self), QAudioOutput(self)
        self.single.setAudioOutput(self.single_out)
        self.metronome = Metronome(page.temp.name, self)
        self.since = QElapsedTimer()
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        # верхняя строка
        self.levels = Segments([(str(k), v) for k, v in arrange.LEVELS.items()], str(self.level), 128, 40, True)
        self.levels.changed.connect(lambda key: self.choose(int(key)))
        self.how = {"repeat": False, "pedal": kept.get("notes_pedal") if kept.get("notes_pedal") in (0, 1, 2, 3) else 3,
                    "net": kept.get("notes_net") if kept.get("notes_net") in transcribe.NETS else "fast",
                    "full": kept.get("notes_full"), "live": True,
                    "flair": kept.get("notes_flair") if kept.get("notes_flair") in (1, 2, 3, 4, 5) else 3,
                    "style": styles.style_of(kept.get("notes_style")),
                    "band": strings.band_of(kept.get("notes_band"))}
        mix = kept.get("notes_mix") if isinstance(kept.get("notes_mix"), dict) else {}
        self.loud = {k: max(0, min(150, int(mix.get(k, 100)))) if isinstance(mix.get(k, 100), (int, float)) else 100
                     for k in ("piano", "voice", "strings")}
        if self.how["net"] == "song" and not kept.get(songnet.AGREED):
            self.how["net"] = "fast"
        self.net = Segmented([(k, v[0]) for k, v in transcribe.NETS.items()], self.how["net"], 142, 36, True)
        self.full = Segmented([("simple", "Удобно играть"), ("full", "Все ноты")],
                              "full" if self.how["full"] else "simple", 142, 36, True)
        self.live = Segmented([("live", "Как в записи"), ("even", "Ровно")], "live", 142, 36, True)
        self.repeat = Segmented([("on", "Повторять аккорд"), ("off", "Держать")], "off", 152, 36, True)
        self.space = kept.get("notes_space") if kept.get("notes_space") in piano.ROOMS else piano.DEFAULT
        self.rooms = Segmented(list(piano.ROOMS.items()), self.space, 76, 36, True)
        self.rooms.changed.connect(self.set_space)
        self.flair = Segmented([(str(n), str(n)) for n in range(1, 6)], str(self.how["flair"]), 61, 36, True)
        self.style_row = Segmented(list(styles.NAMES.items()), self.how["style"], 80, 36, True)
        self.style_row.changed.connect(lambda key: self.change_how("style", key))
        self.band_row = Segmented([(k, v[0].replace("Без струнных", "Нет").replace("Камерный", "Оркестр")) for k, v in strings.READY.items()]
                                  + [("own", "Свой")], strings.ready_of(self.how["band"]) or "own", 80, 36, True)
        self.band_row.changed.connect(lambda key: key != "own" and self.set_band(strings.band_of(key)))
        self.seats = Seats(self.how["band"])
        self.seats.changed.connect(self.set_band)
        self.band_wait = QTimer(self)
        self.band_wait.setSingleShot(True)
        self.band_wait.setInterval(600)
        self.band_wait.timeout.connect(self.take_band)
        self.pedal = Segmented([("0", "Нет"), ("1", "Чуть"), ("2", "Средне"), ("3", "Полная")],
                               str(self.how["pedal"]), 76, 36, True)
        self.net.changed.connect(self.pick_net)
        self.live.changed.connect(lambda key: self.change_how("live", key == "live"))
        self.full.changed.connect(lambda key: self.change_how("full", key == "full"))
        for name, item in (("repeat", self.repeat), ("pedal", self.pedal), ("flair", self.flair)):
            item.changed.connect(lambda key, name=name:
                                 self.change_how(name, key == "on" if name == "repeat" else int(key)))
        self.how_btn = IconButton("tune", "Как писать", self.toggle_how, "flat", self)
        self.undo_btn = IconButton("undo", "", self.undo, "flat", self)
        self.edit_btn = IconButton("notes", "В редактор", self.to_editor, "flat", self)
        self.left_btn = IconButton("", "Левая", lambda: self.toggle_hand(0), "flat", self)
        self.right_btn = IconButton("", "Правая", lambda: self.toggle_hand(1), "flat", self)
        self.peek_btn = IconButton("notes", "Ноты", self.toggle_peek, "flat", self)
        # сцена
        self.sheets = Sheets()
        self.sheets.picked.connect(self.play_measure)
        self.sheets.touched.connect(self.touch)
        self.scroll = QScrollArea(self)
        self.scroll.setWidget(self.sheets)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sheets.setAttribute(Qt.WA_TranslucentBackground)
        self.scroll.viewport().setAutoFillBackground(False)
        self.slide = QPropertyAnimation(self.scroll.verticalScrollBar(), b"value", self)
        self.slide.setDuration(420)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.scroll.verticalScrollBar().valueChanged.connect(lambda _: self.card.hide())
        self.side, self.fall, self.peek = Side(self), Fall(self), LinePeek(self)
        self.side.picked.connect(self.opened)
        self.peek.sheets = self.sheets
        # низ
        self.play_btn = IconButton("play", "", self.toggle, "go", self)
        self.time = label("")
        self.time.setStyleSheet("font-family: 'LOVI Head'; font-size: 12px; font-weight: 800;")
        self.map = SongMap(self)
        self.map.sought.connect(self.seek)
        self.listen = Segments([("piano", "Рояль"), ("song", "С голосом"), ("record", "Запись")], "piano", 88, 40, True)
        self.listen.changed.connect(self.change_source)
        self.loop_btn = IconButton("loop", "", self.toggle_loop, "flat", self)
        self.metro_btn = IconButton("metro", "", self.toggle_metro, "flat", self)
        self.mix_btn = IconButton("mix", "", self.toggle_mix, "flat", self)
        self.hall_btn = IconButton("hall", "", self.open_hall, "flat", self)
        self.rate_btn = IconButton("", "×1", self.change_rate, "flat", self)
        self.note = label("")
        self.note.setAlignment(Qt.AlignCenter)
        self.note.setAttribute(Qt.WA_TransparentForMouseEvents)
        for item in (self.levels, self.time, self.listen, self.note):
            item.setParent(self)
        for item, tip in ((self.play_btn, "Играть или пауза (пробел)"), (self.undo_btn, "Отменить правку ноты"),
                          (self.edit_btn, "Открыть эти ноты в «Нотном редакторе»"),
                          (self.left_btn, "Левая рука: слышно или нет"), (self.right_btn, "Правая рука: слышно или нет"),
                          (self.peek_btn, "Строка нот над клавишами"), (self.loop_btn, "Крутить четыре такта по кругу (L)"),
                          (self.metro_btn, "Метроном: щёлкает вместе с музыкой"),
                          (self.mix_btn, "Громкость рояля, голоса и струнных"),
                          (self.hall_btn, "Слушать из зала: сцена с музыкантами"),
                          (self.rate_btn, "Замедлить без изменения высоты")):
            item.setToolTip(tip)
            item.setAccessibleName(tip)
        for item in (self.left_btn, self.right_btn, self.peek_btn):
            item.set_on(True)
        self.how_card, self.card = HowCard(self), NoteCard(self)
        self.mix_card = HowCard(self)
        self.faders = {}
        for name, title in (("piano", "Рояль"), ("voice", "Голос"), ("strings", "Струнные")):
            item = Fader(title, 0, 150, 100, lambda v: f"{v}%", lambda v, name=name: self.set_loud(name, v))
            item.setFixedWidth(248)
            item.now = self.loud[name]
            self.faders[name] = item
        self.card.asked.connect(self.edit)
        self.caps, self.foot = [], 0
        self.built.connect(self.on_built)
        self.sounded.connect(self.on_sound)
        self.staged.connect(self.on_staged)
        self.preparing.connect(self.on_preparing)
        self.ready_line = ""
        self.toned.connect(self.on_tone)
        self.layers = Layers(self)
        self.stepped.connect(self.on_step)
        self.setFocusPolicy(Qt.StrongFocus)
        self.skin()
        self.show_look()
        self.hide()

    # --- подготовка --------------------------------------------------------------------
    def open(self, result, path):
        """Новый разбор или правки: всё пересчитывается заново."""
        self.stop()
        if result is not self.result:
            self.steps, self.loop = [], None
            self.loop_btn.set_on(False)
        self.result, self.made, self.sounds = result, {}, {}
        self.waves = {}
        self.title, self.artist = split_name(path)
        self.sheets.show_pages([], engrave.Options())
        self.fall.show_song(None, None)
        self.map.show_result(result)
        self.choose(self.level)

    def options(self, level):
        style = styles.NAMES[self.how["style"]] if level == 6 and self.how["style"] != "pop" else ""
        band = strings.called(self.how["band"]) if level in (5, 6) else ""
        names = " · ".join(x for x in (self.artist, arrange.LEVELS.get(level), style, band) if x)
        return engrave.Options(title=self.title, subtitle=names)

    def remember(self, **values):
        store.save_settings({**store.load_settings(), **values})

    def pick_net(self, key):
        """MuScriptor — чужая модель со своими условиями: до первой загрузки человек их видит."""
        if key == "song" and not store.load_settings().get(songnet.AGREED):
            self.net.select(self.how["net"])

            def agreed():
                self.remember(**{songnet.AGREED: True})
                self.net.select("song")
            return Ask(self.window(), "Условия MuScriptor", songnet.TERMS, yes="Согласен", no="Отмена",
                       on_yes=agreed, danger=False, high=270)
        self.change_how("net", key)

    def change_how(self, name, value):
        if self.how[name] == value:
            return
        self.how[name] = value
        if name in ("net", "full", "pedal", "flair", "style", "band"):
            self.remember(**{"notes_" + name: value})
        for level in (5, 6) if name in ("repeat", "pedal", "flair", "style", "band") else (4,):
            self.made.pop(level, None)
        if name != "band":
            self.choosing = False
            self.how_card.hide()
        self.choose(self.level)

    def set_band(self, band):
        """Состав струнных: числа на карточке меняются сразу, ноты — когда человек закончил выбирать."""
        self.choosing = not self.how_card.isHidden()
        self.seats.show_band(band)
        ready = strings.ready_of(band) or "own"
        if self.band_row.key() != ready:
            self.band_row.blockSignals(True)
            self.band_row.select(ready)
            self.band_row.blockSignals(False)
        self.band_wait.start()

    def take_band(self):
        if self.level in (5, 6):
            self.change_how("band", dict(self.seats.band))

    def choose(self, level):
        self.pause()
        self.close_cards()
        if level != self.level:
            self.remember(notes_level=level)
        self.level = level
        self.layers.stop()
        if self.levels.key() != str(level) and str(level) in self.levels.keys:
            self.levels.blockSignals(True)
            self.levels.select(str(level))
            self.levels.blockSignals(False)
        self.how_btn.setText("Как играть")
        self.arrange_all()
        if level in self.made:
            return self.show_level()
        self.player.setSource(QUrl())
        self.key = None
        self.sheets.show_pages([], engrave.Options())
        self.fall.show_song(None, None)
        self.say("Пишу ноты…")
        self.write()

    def write(self):
        """Написать ноты текущего уровня в фоне. Старые листы остаются на экране, пока новые не готовы."""
        self.token += 1
        self.busy = True
        token, result, level, options = self.token, self.result, self.level, self.options(self.level)
        how, page = dict(self.how), self.page
        # слушать запись долго: вместо сухой строки — «Расслоение». При первом открытии идёт «Нотный луч»
        if level in arrange.HEARS and not transcribe.ready(result, how["net"]) and self.isVisible() and page.beam.isHidden():
            self.say("")
            self.layers.begin(result["wave"], how["net"] == "piano")
        else:
            self.layers.stop()

        def stop():
            return token != self.token

        def work():
            made, error = None, ""
            try:
                heard = transcribe.slot(how["net"])
                if level in arrange.HEARS and not transcribe.ready(result, how["net"]):
                    say = lambda share, line: self.stepped.emit(share * .8, line)
                    result[heard] = listen(page.audio, how["net"],
                                           backing.cache(model.session(page.home, page.path)), say, stop,
                                           transcribe.guide(result))
                with LOCK:
                    if stop():
                        return
                    if level in arrange.HEARS:
                        self.tuned = rechord.apply(result, result[heard], transcribe.TRUST[how["net"]])
                    made = build(result, level, options,
                                 lambda share, line: self.stepped.emit(.8 + share * .2, line), stop, how)
                    made["id"] = token
            except toolwork.Cancelled:
                return
            except Exception as problem:
                error = str(problem)[:160] or "неизвестная ошибка"
            self.built.emit(token, level, made, error)

        threading.Thread(target=work, daemon=True).start()

    def on_step(self, share, line):
        if not self.busy:
            return
        if self.layers.isHidden():
            return self.say(line + "…")
        self.layers.progress(share, line)

    def on_built(self, token, level, made, error):
        if token != self.token:
            return
        self.layers.stop()
        self.busy = False
        if error:
            return self.say("Ноты не получились: " + error)
        self.made[level] = made
        self.show_level()

    def show_level(self):
        made = self.made[self.level]
        self.busy = False
        self.say("")
        bar = self.scroll.verticalScrollBar()
        kept, self.keep = bar.value() if self.keep else 0, False
        self.sheets.show_pages(made["pages"], self.options(self.level), made["timing"])
        self.fall.show_song(self.result, made["timing"])
        self.map.show_result(self.result)
        self.line_now = None
        self.arrange_all()
        self.sheets.ensurePolished()
        bar.setValue(kept)
        self.sound()
        self.show_moment()
        if self.origin:
            self.find_again()

    def say(self, line):
        self.note.setText(line)
        self.note.setVisible(bool(line))
        self.note.raise_()

    def timing(self):
        made = self.made.get(self.level)
        return made["timing"] if made else None

    # --- звук ----------------------------------------------------------------------------
    def wanted(self):
        """Какой звук нужен сейчас: (что играет, руки, скорость)."""
        if self.source == "record":
            return "record", self.page.source_file(), self.rate
        return self.source, self.made[self.level]["id"], (self.left_btn.on, self.right_btn.on), self.space, self.rate

    def set_space(self, space):
        """Помещение, где стоит рояль: ноты те же, меняется только звук."""
        self.space = space
        self.remember(notes_space=space)
        if self.source != "record":
            self.swap()

    def sound(self):
        """Поставить нужный звук: готовый сразу, иначе сделать в фоне."""
        if self.level not in self.made:
            return
        key = self.wanted()
        self.key = key
        if key in self.sounds:
            return self.put(self.sounds[key])
        self.player.setSource(QUrl())
        self.play_btn.setEnabled(False)
        self.ready_line = ""
        self.show_time()
        page, space = self.page, self.space
        mix, song = page.audio, page.path
        token, score = self.token, self.made[self.level]["score"]
        folder, rate, hands = self.page.temp.name, self.rate, (self.left_btn.on, self.right_btn.on)
        name = os.path.join(folder, f"notes-{self.page.number}-{abs(hash(key))}")
        waves = self.waves

        def gone():
            return key != self.key or token != self.token

        def kept(what, make):
            """Дорожка, которую уже сводили, второй раз не сводится."""
            if what not in waves:           # в памяти — 16 бит и множитель: вдвое легче
                wave = make()
                top = max(1e-6, float(np.abs(wave).max()))
                waves[what] = ((wave * (32767 / top)).astype(np.int16), top / 32767)
                while len(waves) > 4:
                    waves.pop(next(iter(waves)))
                return wave
            packed, scale = waves[what] = waves.pop(what)
            return packed.astype(np.float32) * np.float32(scale)

        def say(share, line):
            self.preparing.emit(token, key, f"{line} {share * 100:.0f}%")

        def work():
            ready, error = None, ""
            try:
                if key[0] == "record":
                    ready = key[1]
                    if rate != 1:
                        from .page import stretch
                        ready = name + "-slow.wav"
                        if not stretch(key[1], ready, rate):
                            raise toolwork.Failed("замедлить не получилось")
                else:
                    ready = self.tracks(key[0], score, hands, space, rate, mix, page, song, name, kept, say, gone)
            except toolwork.Cancelled:
                return
            except Exception as problem:
                ready, error = None, str(problem)[:120] or "неизвестная ошибка"
            self.sounded.emit(token, key, ready, error)

        threading.Thread(target=work, daemon=True).start()

    def tracks(self, source, score, hands, space, rate, mix, page, song, name, kept, say, gone):
        """{"stems": {имя: int16 (N, 2)}, "unit": общий множитель}: рояль, струнные и, если просили, голос."""
        live = source == "song"         # с голосом — по часам записи, без него — ровно
        # подпись самих нот: сменился состав струнных — рояль сводить заново незачем
        mine = hash((score.hall, score.swing, repr([(m.pedal, m.lines) for m in score.measures])))
        ours = hash(repr([(p.key, p.count, p.measures) for p in score.strings]))

        def halt():
            if gone():
                raise toolwork.Cancelled()
            return False
        out = {}
        if live:
            def sing():
                minus = backing.make(mix, backing.cache(model.session(page.home, song)), lambda v, _: say(v, "голос"), gone)
                if backing.share(mix, minus) < backing.HARDLY:
                    raise toolwork.Failed("голоса в записи почти нет")
                return mix - minus
            out["voice"] = kept(("voice", song), sing)
        halt()
        out["piano"] = kept(("piano", mine, hands, space, live), lambda: piano.render(
            score, lambda v: say(v, "рояль"), gone, hands, live or None, space)[0])
        halt()
        if score.strings and bows.ready():
            def play():
                when, starts = piano.clock(score, live or score.live)
                wave = bows.render(score.strings, strings.played(score, score.strings, when), out["piano"].shape[1], space,
                                   gone, lambda v: say(v, "струнные"))
                halt()
                level = piano.loudness(wave)
                return wave * (piano.loudness(out["piano"]) * .8 / level if level else 1)
            out["strings"] = kept(("strings", ours, mine, space, live), play)
        halt()
        if live:                        # рояль и струнные встают на место песни и рядом с голосом
            a, long = int(max(0.0, score.begin) * piano.RATE), out["voice"].shape[1]
            level = piano.loudness(out["piano"])
            scale = piano.loudness(out["voice"]) * .75 / level if level else 1
            for part in ("piano", "strings"):
                if part in out:
                    wave = np.zeros((2, long), np.float32)
                    size = min(out[part].shape[1], long - a)
                    wave[:, a:a + size] = out[part][:, :size] * scale
                    out[part] = wave
        whole = sum(out.values()) if len(out) > 1 else next(iter(out.values()))
        peak = float(np.abs(whole).max())
        stems = {}
        for part, wave in out.items():          # каждая дорожка — в полный размах, множитель хранится рядом
            top = max(1e-6, float(np.abs(wave).max()))
            stems[part] = ((wave.T * (.98 / top) * 32767).astype("<i2"), top / .98)
        if rate != 1:
            from .page import stretch
            for part, (wave, top) in list(stems.items()):
                halt()
                plain, slow = f"{name}-{part}.wav", f"{name}-{part}-slow.wav"
                voice.write_audio(wave.T.astype(np.float32) / 32768, plain, "wav")
                if not stretch(plain, slow, rate):
                    raise toolwork.Failed("замедлить не получилось")
                stems[part] = ((voice.read_audio(slow).T * 32767).astype("<i2"), top)
                os.remove(plain)
                os.remove(slow)
        unit = min(1.0, .9 / peak) if peak else 1.0
        return {"stems": {k: v[0] for k, v in stems.items()}, "unit": {k: v[1] * unit for k, v in stems.items()},
                "spare": name + "-mix.wav"}

    def gains(self, ready):
        """Громкость дорожек: 100% — как задумано, ползунок идёт по слуху, а не по числам."""
        return {k: unit * (self.loud[k] / 100) ** 1.6 for k, unit in ready["unit"].items()}

    def set_loud(self, name, value):
        self.loud[name] = value
        self.remember(notes_mix=dict(self.loud))
        ready = self.sounds.get(self.key)
        if isinstance(ready, dict) and name in ready["unit"]:
            self.player.setGain(name, self.gains(ready)[name])

    def toggle_mix(self):
        """«Громкость»: только те дорожки, что сейчас звучат."""
        if not self.mix_card.isHidden():
            return self.mix_card.hide()
        self.close_cards()
        ready = self.sounds.get(self.key)
        names = [n for n in self.faders if (n in ready["unit"] if isinstance(ready, dict) else
                                            n == "piano" or n == "voice" and self.source == "song"
                                            or n == "strings" and any(self.how["band"].values()))]
        self.mix_card.show_faders([self.faders[n] for n in names])
        box = self.mix_btn.geometry()
        self.mix_card.move(min(self.width() - self.mix_card.width() - 4, box.center().x() - self.mix_card.width() // 2),
                           box.top() - self.mix_card.height() - 12)

    def on_sound(self, token, key, ready, error):
        if token != self.token or key != self.key:
            return
        if error:
            self.pending = None
            if key[0] == "song":            # остаёмся не в тишине, а на рояле
                self.listen.select("piano")
            return self.page.toast("Звук не получился: " + error)
        self.sounds[key] = ready
        heavy = [k for k, v in self.sounds.items() if isinstance(v, dict)]
        for old in heavy[:-1]:              # дорожки большие: готовый набор держим один, остальное — в waves
            self.sounds.pop(old)
        self.put(ready)
        if self.hall_wait:
            self.open_hall()

    def on_preparing(self, token, key, line):
        if token == self.token and key == self.key:
            self.ready_line = line
            self.show_time()

    def put(self, path):
        resume = self.pending[1] if self.pending else False
        self.pending = (self.moment, resume)
        if isinstance(path, dict):
            self.player.setStems(path["stems"], self.gains(path), path["spare"])
        else:
            self.player.setSource(QUrl.fromLocalFile(path))
        self.play_btn.setEnabled(True)
        self.show_time()

    def media(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.pending:
            (moment, resume), self.pending = self.pending, None
            self.player.setPosition(self.heard_at(moment))
            if resume:
                self.start()
        elif status == QMediaPlayer.EndOfMedia and self.clock.isActive():
            self.pause()

    def heard_at(self, moment):
        """Секунды записи → миллисекунды в том файле, который играет."""
        timing = self.timing()
        if self.source == "piano" and timing:
            moment = timing.piano.time(max(0.0, min(timing.total, timing.record.beat(moment))))
        return max(0, int(moment / self.rate * 1000))

    def now(self):
        """Где мы в записи. Плеер отвечает шагами, между ними досчитываем сами: движение плавное."""
        raw = self.player.position()
        if raw != self.anchor:
            self.anchor = raw
            self.since.restart()
        at = (raw + (min(160, self.since.elapsed()) if self.playing() else 0)) / 1000 * self.rate
        timing = self.timing()
        if self.source == "piano" and timing:
            q = timing.piano.beat(at)
            at = timing.record.time(min(q, timing.total))
        return at

    def playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def toggle(self):
        if self.level not in self.made or not self.play_btn.isEnabled():
            return
        if self.playing():
            return self.pause()
        end = self.timing().record.marks[-1] if self.source == "piano" else self.result["duration"]
        if self.moment >= end - .1:
            self.seek(self.timing().record.marks[0] if self.source == "piano" else 0)
        self.start()

    def start(self):
        self.close_cards()
        self.player.play()
        self.play_btn.set_icon("pause")
        self.anchor = None
        self.metronome.reset(self.moment, self.timing().record.marks)
        self.clock.start(16)

    def pause(self):
        if self.clock.isActive():
            self.moment = max(0.0, self.now())
        self.player.pause()
        self.clock.stop()
        self.play_btn.set_icon("play")

    def stop(self):
        self.pause()
        self.player.setSource(QUrl())
        self.pending = self.key = None

    def seek(self, moment):
        """Перейти к секунде записи, не меняя, играем мы или стоим."""
        if self.result:
            self.moment = max(0.0, min(self.result["duration"] - .05, moment))
            if self.pending:
                self.pending = (self.moment, self.pending[1])
            else:
                self.player.setPosition(self.heard_at(self.moment))
                self.anchor = None
            if self.timing():
                self.metronome.reset(self.moment, self.timing().record.marks)
            self.show_moment()

    def play_measure(self, index):
        timing = self.timing()
        if timing:
            self.close_cards()
            self.seek(timing.record.marks[timing.starts[index]] + .001)
            if self.play_btn.isEnabled() and not self.pending:
                self.start()

    def tick(self):
        timing = self.timing()
        if not timing:
            return self.pause()
        at = self.now()
        if self.loop and at >= self.loop[1] - .02:
            return self.seek(self.loop[0])
        self.moment = at
        if self.source == "piano" and self.player.position() / 1000 * self.rate > timing.piano.marks[-1] + 1.5:
            self.pause()
        if self.metronome.on:
            q = timing.record.beat(at + .02)
            if 0 <= q < timing.total:
                self.metronome.follow(at, timing.record.marks, timing.number(q)[0])
        self.show_moment()

    def show_moment(self):
        timing = self.timing()
        if not timing:
            return
        q = timing.record.beat(self.moment)
        self.sheets.follow(q if -.01 <= q <= timing.total else -1.0)
        self.map.follow(self.moment, self.loop)
        if self.look == "keys":
            self.fall.follow(self.moment)
            self.peek.update()
        else:
            self.side.follow(self.result, self.moment, timing.number(max(0.0, min(timing.total - .001, q))))
        self.show_time()
        index = timing.measure(max(0.0, q))
        box = self.sheets.line_rect(index)
        if box and box.top() != self.line_now:
            self.line_now = box.top()
            bar, high = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
            if not bar.value() <= box.top() or not box.bottom() <= bar.value() + high:
                goal = max(0, min(bar.maximum(), int(box.top() - min(60, high * .1))))
                self.slide.stop()
                if self.isVisible():
                    self.slide.setStartValue(bar.value())
                    self.slide.setEndValue(goal)
                    self.slide.start()
                else:
                    bar.setValue(goal)

    def show_time(self):
        if not self.result:
            return
        timing = self.timing()
        bar = timing.measure(max(0.0, timing.record.beat(self.moment))) + 1 if timing else 1
        second = f"такт {bar}" if self.play_btn.isEnabled() else self.ready_line or "готовлю звук"
        line = f"{model.stamp(self.moment)} / {model.stamp(self.result['duration'])}\n{second}"
        if line != self.time.text():
            self.time.setText(line)

    # --- переключатели -------------------------------------------------------------------
    def swap(self):
        """Звук меняется на ходу: место сохраняется, игра продолжается, когда новый готов."""
        resume = self.playing() or bool(self.pending and self.pending[1])
        self.pause()
        self.pending = (self.moment, resume)
        self.sound()

    def change_source(self, key):
        if key != self.source:
            self.pause()                    # место считается ещё по старому звуку
            resume = bool(self.pending and self.pending[1])
            self.source, self.pending = key, (self.moment, resume)
            self.sound()

    def to_editor(self):
        """Эти же ноты — в «Нотный редактор», на то же место песни."""
        made = self.made.get(self.level)
        if not made:
            return
        from ..notation.model import Q, from_arranged
        self.pause()
        score = from_arranged(made["score"], self.title, self.artist)
        beat = max(0.0, self.timing().record.beat(self.moment))
        box, song, moment = self.page.box, self.page.path, self.moment
        from ..notation import warm
        warm.finish()
        box.open("notes")
        if box.page is not None and box.page.key == "notes":
            box.page.take(score, song, int(beat * Q), moment)

    def toggle_hand(self, hand):
        item, other = (self.left_btn, self.right_btn) if hand == 0 else (self.right_btn, self.left_btn)
        if item.on and not other.on:        # молчать обеим незачем: меняемся местами
            other.set_on(True)
        item.set_on(not item.on)
        self.fall.hands = [self.left_btn.on, self.right_btn.on]
        self.fall.update()
        if self.source != "record":
            self.swap()

    def toggle_peek(self):
        self.peek_btn.set_on(not self.peek_btn.on)
        self.arrange_all()

    def toggle_metro(self):
        self.metronome.on = not self.metronome.on
        self.metro_btn.set_on(self.metronome.on)
        if self.timing():
            self.metronome.reset(self.moment, self.timing().record.marks)

    def toggle_loop(self):
        timing = self.timing()
        if not timing:
            return
        if self.loop:
            self.loop = None
        else:
            first = timing.measure(max(0.0, min(timing.total - .001, timing.record.beat(self.moment))))
            last = min(len(timing.starts), first + 4)
            marks = timing.record.marks
            self.loop = (marks[timing.starts[first]],
                         marks[timing.starts[last] if last < len(timing.starts) else timing.total])
        self.loop_btn.set_on(bool(self.loop))
        self.show_moment()

    def change_rate(self):
        self.pause()
        self.pending = (self.moment, False)
        self.rate = RATES[(RATES.index(self.rate) + 1) % len(RATES)]
        self.rate_btn.setText("×1" if self.rate == 1 else f"×{self.rate}".replace(".", ","))
        self.sound()

    def set_look(self, look):
        if look != self.look:
            self.look = look
            self.remember(notes_view=look)
        self.show_look()
        self.arrange_all()
        self.show_moment()

    def show_look(self):
        keys = self.look == "keys"
        for item in (self.fall, self.left_btn, self.right_btn, self.peek_btn):
            item.setVisible(keys)
        self.scroll.setVisible(not keys)
        self.close_cards()

    # --- правка нот ----------------------------------------------------------------------
    def close_cards(self):
        self.card.hide()
        self.mix_card.hide()
        if not self.choosing:           # состав ещё выбирают: ноты меняются, карточка остаётся
            self.how_card.hide()
        self.origin = None
        if self.sheets.chosen:
            self.sheets.chosen = []
            self.sheets.update()

    def touch(self, name):
        """Щёлкнули по ноте на листе (или мимо, тогда name пустое)."""
        self.close_cards()
        note = self.sheets.route.owner.get(name) if name and self.sheets.route else None
        if not note:
            return
        self.pause()
        self.sheets.chosen = note[4]
        self.sheets.update()
        origin = self.made[self.level]["score"].origins.get(note[5])
        self.origin = list(origin) if origin else None
        self.show_card(note, self.sheets.note_rect(name))
        self.hear_note(note[2])

    def show_card(self, note, box):
        spot = QRectF(self.sheets.mapTo(self, box.topLeft().toPoint()), box.size())
        beats = note[1] - note[0]
        long = f"{beats:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        if self.origin:
            line = f"{'Правая' if note[3] else 'Левая'} рука, длится долей: {long}"
        else:
            line = f"{'Правая' if note[3] else 'Левая'} рука, длится долей: {long}"
        self.card.show_note(note[2], note[3], line, bool(self.origin), spot)

    def find_again(self):
        """После правки листы новые: находим ту же ноту и возвращаем к ней карточку."""
        origins, timing = self.made[self.level]["score"].origins, self.timing()
        note = next((n for n in timing.notes if origins.get(n[5]) == self.origin), None)
        box = self.sheets.note_rect(note[4][0]) if note else None
        if not box:
            return self.close_cards()
        self.sheets.chosen = note[4]
        self.show_card(note, box)

    def edit(self, kind):
        note = next((n for n in self.timing().notes if n[4] == self.sheets.chosen), None) if self.timing() else None
        if not note:
            return
        if kind == "hear":
            return self.hear_note(note[2])
        if not self.origin or self.busy:        # прошлая правка ещё пишется
            return
        slot = transcribe.slot(self.how["net"])
        before = copy.deepcopy(self.result[slot])
        marks = self.timing().record
        length = marks.time(note[1]) - marks.time(note[0])
        self.origin = edit.apply(self.result[slot], self.origin, kind, note[3],
                                 length / max(.01, note[1] - note[0]), length)
        if self.result[slot] == before:
            return
        self.steps = [*self.steps[-49:], (slot, before)]
        if self.origin:
            if kind in ("up", "down"):
                self.hear_note(self.origin[2])
        else:
            self.card.hide()
            self.sheets.chosen = []
        self.rewrite()

    def undo(self):
        if self.steps and not self.busy:
            slot, before = self.steps[-1]
            self.steps = self.steps[:-1]
            self.result[slot] = before
            self.close_cards()
            self.rewrite()

    def rewrite(self):
        """Ноты поменялись: пишем листы заново, на экране пока старые."""
        self.pause()
        self.keep = True
        self.arrange_all()
        for level in list(self.made):
            if level != self.level:
                del self.made[level]
        self.changed.emit()
        self.write()

    def hear_note(self, midi):
        target = os.path.join(self.page.temp.name, f"tone-{midi}.wav")

        def work():
            try:
                if not os.path.exists(target):
                    part = target + ".part.wav"
                    voice.write_audio(piano.tone(midi, .9, .7, piano.available()), part, "wav")
                    os.replace(part, target)
                self.toned.emit(target)
            except Exception:       # без звука правка всё равно работает
                pass
        threading.Thread(target=work, daemon=True).start()

    def on_tone(self, path):
        self.single.setSource(QUrl())
        self.single.setSource(QUrl.fromLocalFile(path))
        self.single.play()

    # --- вид -----------------------------------------------------------------------------
    def toggle_how(self):
        self.choosing = False
        if not self.how_card.isHidden():
            return self.how_card.hide()
        self.close_cards()
        rows = [("Кто слушает запись", self.net), ("Сколько нот писать", self.full),
                ("Темп рояля", self.live)] if self.level == 4 else \
            [("Правая рука", self.repeat), ("Педаль", self.pedal), ("Реверберация", self.rooms),
             ("Струнные", self.band_row), ("Сколько музыкантов", self.seats)] if self.level == 5 else \
            [("Стиль", self.style_row), ("Креативность", self.flair), ("Педаль", self.pedal), ("Реверберация", self.rooms),
             ("Струнные", self.band_row), ("Сколько музыкантов", self.seats)]
        line = transcribe.NETS[self.how["net"]][1] if self.level == 4 else ""
        wide = self.style_row.width()          # строки одной ширины
        for item in (self.flair, self.pedal, self.rooms, self.repeat):
            item.set_cell(wide // len(item.keys))
        box = self.how_btn.geometry()
        self.how_card.show_rows(rows, line, box.right() + 4, box.bottom() + 8)

    def resizeEvent(self, _):
        self.arrange_all()

    def skin(self):
        """Тонкая полоса прокрутки вместо системной; цвета берутся из темы."""
        self.scroll.setStyleSheet(f"""
            QScrollArea {{ border: none; background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 4px; min-height: 48px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}""")

    def arrange_all(self):
        w, h = self.width(), self.height()
        if w < 50:
            return
        self.close_cards() if not self.origin else None
        self.caps = []
        self.levels.set_cell(128 if w > 1060 else 118)
        self.levels.move(0, 0)
        # справа от уровней: плашка с тем, что нужно именно сейчас
        self.how_btn.setVisible(self.level in (5, 6))
        self.undo_btn.setVisible(bool(self.steps) and self.level == 4)
        x = w
        groups = [[self.undo_btn], [self.how_btn, self.edit_btn], [self.left_btn, self.right_btn, self.peek_btn]]
        room = w - self.levels.width() - 24
        need = sum(i.sizeHint().width() + 8 for g in groups for i in g if not i.isHidden())
        for group in groups:
            items = [i for i in group if not i.isHidden()]
            if not items:
                continue
            for item in items:
                item.compact = need > room and bool(item.icon_name)
            wides = [44 if i.compact or not i.text() else i.sizeHint().width() for i in items]
            x -= sum(wides) + 2 * (len(items) - 1) + 8
            self.caps.append(QRectF(x, 0, sum(wides) + 2 * (len(items) - 1) + 8, 40))
            at = x + 4
            for item, wide in zip(items, wides):
                item.setGeometry(int(at), 3, wide, 34)
                at += wide + 2
            x -= 8
        # низ
        low = h - 62
        self.play_btn.setGeometry(4, low + 4, 54, 54)
        self.time.setGeometry(68, low + 5, 104, 52)
        items = (self.hall_btn, self.mix_btn, self.loop_btn, self.metro_btn, self.rate_btn)
        self.mix_btn.setVisible(self.source != "record")
        items = tuple(i for i in items if not i.isHidden())
        wides = tuple(60 if i is self.rate_btn else 44 for i in items)
        span = sum(wides) + 2 * len(wides) + 6
        at = w - span
        self.caps.append(QRectF(at, low + 9, span, 44))
        at += 4
        for item, wide in zip(items, wides):
            item.setGeometry(int(at), low + 12, wide, 38)
            at += wide + 2
        left = self.caps[-1].x() - 10 - self.listen.width()
        self.listen.move(int(left), low + 11)
        self.map.setGeometry(178, low + 6, int(left - 14 - 178), 50)
        # сцена
        top, bottom = 52, low - 10
        side = self.look == "sheet" and w >= 860
        self.side.setVisible(side)
        self.scroll.setGeometry(0, top, w - (Side.WIDE + 14 if side else 0), bottom - top)
        self.side.setGeometry(w - Side.WIDE, top, Side.WIDE, bottom - top)
        self.fall.setGeometry(0, 46, w, bottom - 46)
        peek = self.look == "keys" and self.peek_btn.on and self.level in self.made
        self.peek.setVisible(peek)
        tall = 0
        if peek:
            tall = min(self.peek.wanted(w - 16), int((bottom - 46) * .26))
            self.peek.setGeometry(0, 46 + 84, w, tall)
            self.peek.raise_()
        self.fall.top = 86 + (tall + 6 if peek else 0)
        self.fall.update()
        self.note.setGeometry(0, top, w, bottom - top)
        self.layers.setGeometry(self.scroll.geometry())
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        for box in self.caps:
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)

    def mousePressEvent(self, _):
        self.choosing = False
        self.close_cards()

    def keyPressEvent(self, event):
        key, native = event.key(), event.nativeVirtualKey()
        if key == Qt.Key_Space:
            self.toggle()
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.seek(self.moment + (-3 if key == Qt.Key_Left else 3))
        elif (key == Qt.Key_Z or native == 90) and event.modifiers() & Qt.ControlModifier:
            self.undo()
        elif key == Qt.Key_L or native == 76:
            self.toggle_loop()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace) and not self.card.isHidden():
            self.edit("drop")
        else:
            super().keyPressEvent(event)

    def escape(self):
        """Закрыть всплывшее. False — закрывать было нечего."""
        if self.card.isHidden() and self.how_card.isHidden() and self.mix_card.isHidden():
            return False
        self.choosing = False
        self.close_cards()
        return True

    def open_hall(self, again=False):
        """«Слушать из зала»: те же ноты и тот же звук, но на сцене."""
        if self.stage and not again or self.level not in self.made or self.source == "record" and not self.timing():
            return
        if self.source == "record":         # на сцене играют наши ноты, а не запись
            self.listen.select("piano")
        ready = self.sounds.get(self.key)
        if not isinstance(ready, dict):
            self.page.toast("Звук ещё готовится, сцена откроется через секунду")
            self.hall_wait = True
            return
        self.hall_wait = False
        from . import hall
        score, live = self.made[self.level]["score"], self.source == "song"
        sung = ready["stems"].get("voice") if self.rate == 1 else None
        begin = max(0.0, score.begin) if live else 0.0
        who = self.who.get(self.page.path, "auto")
        self.close_cards()
        self.choosing = False

        def work():
            try:
                data = hall.scene(score, live, begin, sung, self.title, self.artist, who)
            except Exception as problem:
                data = str(problem)[:120]
            self.staged.emit(data)
        threading.Thread(target=work, daemon=True).start()

    def on_staged(self, data):
        if isinstance(data, str) or self.isHidden():
            return self.page.toast("Сцена не открылась: " + str(data)) if isinstance(data, str) else None
        from . import hall
        if self.stage:                      # сменили, кто поёт: та же сцена, другие люди
            return self.stage.open(data)
        try:
            self.stage = hall.Hall(self.window(), self.hall_time)
        except ImportError:
            return self.page.toast("Сцена не открылась: в этой сборке нет браузерного движка")
        self.stage.asked.connect(self.hall_word)
        self.stage.failed.connect(self.hall_failed)
        self.stage.open(data)

    def hall_time(self):
        """Секунда в дорожках: по ней сцена двигает руки."""
        return self.player.position() / 1000 * self.rate, self.playing()

    def hall_word(self, word):
        if word == "play":
            self.toggle()
        elif word == "close":
            self.leave_hall()
        elif word.startswith("who="):
            self.who[self.page.path] = word[4:]
            self.open_hall(again=True)
        elif word.startswith("seek="):
            at, timing = float(word[5:]), self.timing()
            self.seek(timing.record.time(min(timing.piano.beat(at), timing.total)) if self.source == "piano" else at)
        if self.stage:
            self.stage.tick()

    def hall_failed(self, why):
        self.leave_hall()
        self.page.toast("Слушать из зала не получилось: " + why)

    def leave_hall(self):
        if self.stage:
            stage, self.stage = self.stage, None
            stage.leave()
            self.setFocus()

    def close_view(self):
        self.leave_hall()
        self.stop()
        self.token += 1
        self.busy = False
        self.layers.stop()
        self.hide()
        self.closed.emit()

    def hideEvent(self, event):
        self.pause()
        super().hideEvent(event)

    def export(self):
        if self.level in self.made:
            self.pause()
            ExportDialog(self).exec()


class ExportDialog(QDialog):
    """Предпросмотр листов A4 и настройки перед сохранением."""

    def __init__(self, view):
        super().__init__(view.window())
        self.view = view
        self.parts, self.scores = [], {}
        self.setWindowTitle("Ноты в PDF")
        self.resize(940, 700)
        self.setStyleSheet(sheet() + f"""
            QDialog {{ background: {T['bg']}; }}
            QLineEdit {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 10px;
                         padding: 8px 10px; color: {T['fg']}; }}
            QCheckBox {{ color: {T['fg']}; spacing: 8px; }}
            QScrollArea {{ border: 1px solid {T['line']}; border-radius: 14px; background: {T['soft']}; }}""")
        self.title = QLineEdit(view.title)
        self.author = QLineEdit(view.artist)
        self.title.setAccessibleName("Название")
        self.author.setAccessibleName("Подпись под названием")
        self.levels = {}
        levels = QGridLayout()
        for n, (key, name) in enumerate(arrange.LEVELS.items()):
            item = button(name, "tabon" if key == view.level else "tab", lambda key=key: self.flip(key))
            self.levels[key] = (item, key == view.level)
            levels.addWidget(item, n // 2, n % 2)
        self.size = Segmented([("small", "Мелко"), ("normal", "Обычно"), ("large", "Крупно")],
                              "normal", 90, 32, True)
        self.turn = Segmented([("tall", "Книжная"), ("wide", "Альбомная")], "tall", 135, 32, True)
        self.chords = QCheckBox("Названия аккордов над нотами")
        self.sections = QCheckBox("Названия разделов")
        self.numbers = QCheckBox("Номера страниц")
        for item in (self.chords, self.sections, self.numbers):
            item.setChecked(True)
        self.count = label("")
        self.save_btn = button("Сохранить PDF", "go", self.save)
        side = QVBoxLayout()
        side.setSpacing(9)
        for title, item in (("НАЗВАНИЕ", self.title), ("ИСПОЛНИТЕЛЬ", self.author), ("ЧТО В ФАЙЛЕ", levels),
                            ("РАЗМЕР НОТ", self.size), ("ЛИСТ A4", self.turn)):
            head = label(title)
            head.setStyleSheet(f"color: {T['mu']}; font-size: 10px; font-weight: 800;")
            side.addSpacing(6)
            side.addWidget(head)
            side.addLayout(item) if isinstance(item, QGridLayout) else side.addWidget(item)
        side.addSpacing(8)
        for item in (self.chords, self.sections, self.numbers):
            side.addWidget(item)
        side.addStretch(1)
        side.addWidget(self.count)
        side.addWidget(self.save_btn)
        side.addWidget(button("Отмена", "soft", self.reject))
        panel = QWidget()
        panel.setLayout(side)
        panel.setFixedWidth(320)
        self.shown = QWidget()
        self.column = QVBoxLayout(self.shown)
        self.column.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.column.setSpacing(16)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.shown)
        row = QHBoxLayout(self)
        row.addWidget(scroll, 1)
        row.addWidget(panel)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(350)
        self.wait.timeout.connect(self.refresh)
        for signal in (self.title.textChanged, self.author.textChanged, self.chords.toggled,
                       self.sections.toggled, self.numbers.toggled, self.size.changed, self.turn.changed):
            signal.connect(lambda *_: self.wait.start())
        self.refresh()

    def flip(self, key):
        item, on = self.levels[key]
        if on and sum(v for _, v in self.levels.values()) == 1:
            return  # хотя бы один уровень должен остаться
        self.levels[key] = (item, not on)
        restyle(item, "tabon" if not on else "tab")
        self.wait.start()

    def chosen(self):
        return [key for key, (_, on) in self.levels.items() if on]

    def options(self, level):
        base = engrave.Options(title=self.title.text().strip() or "Без названия",
                               size=self.size.key(), landscape=self.turn.key() == "wide",
                               chords=self.chords.isChecked(), sections=self.sections.isChecked(),
                               numbers=self.numbers.isChecked())
        names = " · ".join(x for x in (self.author.text().strip(), arrange.LEVELS[level]) if x)
        return replace(base, subtitle=names)

    def layouts(self):
        parts = []
        for level in self.chosen():
            if level in arrange.HEARS and not transcribe.ready(self.view.result, self.view.how["net"]):
                raise toolwork.Failed("сначала открой ноты этого вида")
            if level not in self.scores:
                self.scores[level] = arrange.arrange(self.view.result, level, **self.view.how)
            options = self.options(level)
            per_line = 0
            if options.landscape:
                per_line = musicxml.PER_LINE[level] + 1
            elif options.size == "large" and level < 3:
                per_line = 3
            xml = musicxml.write(self.scores[level], options.chords, options.sections, per_line)
            parts.append((engrave.layout(xml, options), options))
        return parts

    def refresh(self):
        self.wait.stop()
        try:
            self.parts = self.layouts()
        except Exception as problem:
            self.parts = []
            self.count.setText("Не получилось: " + str(problem)[:80])
        while self.column.count():
            self.column.takeAt(0).widget().deleteLater()
        total = 0
        for pages, options in self.parts:
            wide = 760 if options.landscape else 520
            wide = min(wide, 540)
            for number, page in enumerate(pages):
                total += 1
                if total > 12:      # длинные выгрузки целиком не рисуем
                    continue
                item = QLabel()
                item.setPixmap(picture(page, number, len(pages), options, wide, self.devicePixelRatioF()))
                self.column.addWidget(item, 0, Qt.AlignHCenter)
        if self.parts:
            self.count.setText(f"Листов в файле: {total}" + (" · показаны первые 12" if total > 12 else ""))
        self.save_btn.setEnabled(bool(self.parts))

    def save(self):
        if self.wait.isActive():
            self.refresh()
        if not self.parts:
            return
        folder = os.path.dirname(self.view.page.path or "")
        name = "".join(c for c in self.parts[0][1].title if c not in '\\/:*?"<>|') or "Ноты"
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить ноты",
                                                os.path.join(folder, name + " (ноты).pdf"), "PDF (*.pdf)")
        if not target:
            return
        try:
            engrave.pdf(target, self.parts)
        except OSError:
            return self.count.setText("Не получилось сохранить: файл занят или папка недоступна")
        self.view.page.toast("Сохранено: " + os.path.basename(target))
        self.accept()
