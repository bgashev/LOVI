"""Cut: монтаж внутри LOVI. Один проект и три режима на выбор: Стол, Лента и Рилс."""
import os
import threading
import time

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QIntValidator, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .. import convert, haze, pdfmaker, stats, toolwork, voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..smart import halt
from ..studio import TOP, FullPage, face, menu, text
from ..toolparts import painter
from ..voiceparts import cool, header, place_header
from ..widgets import T, animate, reduced_motion
from . import captions, colour, export, media, shelfstore, titles
from .bin import Bin
from .keys import letter
from .model import FPS, FORMATS, LAYERS, SIDE_MAX, SIDE_MIN, History, Project, own_key, own_size, q, sort
from .playback import Engine
from .ribbon import Ribbon, ghost, tall_time
from .side import Grid, Props, Shelf, scenery
from .view import View

SIDE, GAP = 22, 10
MODES = (("table", "Стол", "grid"), ("film", "Лента", "cut:film"), ("reel", "Рилс", "phone"))
ABOUT = {"table": "Материалы, просмотр, свойства и дорожки", "film": "Почти весь экран занимает кадр", "reel": "Вертикальный кадр во всю высоту"}
FRAMES = (("9:16", "Вертикальный", "Reels, TikTok, Shorts"), ("16:9", "Широкий", "YouTube, кино"), ("1:1", "Квадрат", "Лента и карусели"), ("led", "LED-экран", "Экраны в городе"))
SIZES = {"table": {"l": 250, "r": 262, "h": 232}, "film": {"l": 270, "r": 262, "h": 184}, "reel": {"l": 250, "r": 262, "h": 220}}
LIMITS = {"l": (190, 420), "r": (210, 420), "h": (150, 420)}
FILES = (*convert.VIDEO_TYPES, *convert.AUDIO_TYPES, *pdfmaker.TYPES)
art.PATHS.update({"cut:home": "M6 6v12M18 6l-8 6l8 6z", "cut:end": "M18 6v12M6 6l8 6l-8 6z", "cut:prev": "M15 6l-6 6l6 6", "cut:nxt": "M9 6l6 6l-6 6", "cut:zones": "M7 3h10v18H7zM14 8v5M10 17h3", "cut:magnet": "M6 4v8a6 6 0 0 0 12 0V4h-4v8a2 2 0 0 1-4 0V4zM6 8h4M14 8h4",
                  "cut:snow": "M12 3v18M4 8l16 8M20 8L4 16", "cut:caps": "M4 6h16v12H4zM7 14h4M13 14h4", "cut:zout": "M7 12h10", "cut:fit": "M4 12h16M8 8l-4 4l4 4M16 8l4 4l-4 4", "cut:pause": "M9 6v12M15 6v12"})


class Signals(QObject):
    imported = Signal(object, object, str)
    art = Signal(str, object, object)
    task = Signal(str, float, str)           # ход фонового дела: имя, доля, слова
    done = Signal(str, object, str)          # имя, результат, ошибка


class Bar(QWidget):
    """Капсула кнопок-значков. items() каждый раз говорит, какие сейчас кнопки и что из них включено."""
    pressed = Signal(str)

    def __init__(self, page, items, high=38):
        super().__init__(page)
        self.items, self.hot = items, None
        self.setFixedHeight(high)
        self.setMouseTracking(True)

    def cells(self):
        out, x, size = [], 3.0, QFontMetricsF(face(12.5, 600))
        for key, icon, words, tip, on, live in self.items():
            wide = 34 if not words else size.horizontalAdvance(words) + 46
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
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
        for box, key, icon, words, _, on, live in self.cells():
            main = key == "play"
            if on or main or self.hot == key:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on or main else blend(T["card"], T["fg"], .08))
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            p.setOpacity(1.0 if live else .32)
            ink = T["on"] if on or main else T["fg"]
            art.sign(p, icon, QRectF(box.left() + 9, box.center().y() - 8, 16, 16), ink, 2)
            if words:
                text(p, box.adjusted(31, 0, -8, 0), words, 12.5, ink, 600, align=LEFT)
            p.setOpacity(1)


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
        p.drawRoundedRect(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), 1.5, 1.5)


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
                made = ask_size(self, self.page.box.host.settings.get("cut_custom"))
                if made:
                    self.page.box.host.set_option("cut_custom", made)
                    self.born.emit(made)
                return
            (self.dropped if cross else self.opened if key[0] == "p" else self.born).emit(key[2:])

    def line(self, p, box, key, icon, name, hint, tail, v):
        """Строка: слева форма кадра в настоящих пропорциях, справа размер, под мышью стрелка."""
        hot = bool(self.hot and self.hot[0] == key)
        p.setOpacity(v)
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(box, 16, 16)
        spot, ink = QPointF(box.left() + 32, box.center().y()), T["ac"] if hot else T["fg"]
        if icon:
            art.sign(p, icon, QRectF(spot.x() - 10, spot.y() - 10, 20, 20), ink, 1.9)
        else:
            w, h = FORMATS[key[2:]]
            k = 30 / max(w, h)
            shape = QRectF(0, 0, w * k, h * k)
            shape.moveCenter(spot)
            p.setPen(QPen(QColor(ink), 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(shape, 3.5, 3.5)
            if key == "f:led":                                 # экран на опоре
                p.drawLine(QPointF(spot.x(), shape.bottom()), QPointF(spot.x(), shape.bottom() + 5))
        x, room = box.left() + 64, box.width() - 64 - (110 if tail else 34)
        text(p, QRectF(x, box.top() + 9, room, 20), name, 14.5, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(x, box.top() + 29, room, 18), hint, 12.5, T["mu"], 500, align=LEFT, elide=True)
        text(p, QRectF(box.right() - 130, box.top(), 92 if hot else 114, box.height()), tail, 12.5, T["fg" if hot else "mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        if hot:
            art.sign(p, "cut:nxt", QRectF(box.right() - 30, box.center().y() - 8, 16, 16), T["ac"], 2.1)
        p.setOpacity(1)

    def paintEvent(self, _):
        p = painter(self)
        box, rows = self.panel(), self.frames()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 26, 26)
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
        self.line(p, last, "o:", "dir", "Открыть видео или фото", "Или брось сюда. Формат возьму из файла", "", max(0.0, min(1.0, self.t * 1.8 - .8)))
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
            p.drawRoundedRect(box, 20, 20)
            pane = QRectF(box.left() + 6, box.top() + 6, box.width() - 12, 88)
            if ident not in self.shots:
                self.shots[ident] = QImage(shot)
            path = QPainterPath()
            path.addRoundedRect(pane, 15, 15)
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
                art.sign(p, "bin", spot.adjusted(6.5, 6.5, -6.5, -6.5), "#FFFFFF")


def ask_size(parent, last=None):
    """Плашка «Свой размер»: ширина и высота рядом. → ключ «1920x540» или None."""
    from ..viewers import sheet
    wide, high = own_size(last) or (1920, 1080)
    row = QWidget()
    across = QHBoxLayout(row)
    across.setContentsMargins(0, 4, 0, 4)
    across.setSpacing(10)
    fields = []
    for words, value in (("Ширина", wide), ("Высота", high)):
        if fields:
            times = QLabel("×")
            times.setStyleSheet(f"color: {T['mu']}; font-size: 20px; padding-top: 18px;")
            across.addWidget(times)
        column = QVBoxLayout()
        column.setSpacing(4)
        name = QLabel(words)
        name.setStyleSheet(f"color: {T['fg']}; font-size: 14px; font-weight: 600;")
        field = QLineEdit(str(value))
        field.setValidator(QIntValidator(1, 99999, field))
        field.setAlignment(Qt.AlignCenter)
        field.setAccessibleName(words)
        field.setStyleSheet("font-size: 20px; font-weight: 700; min-height: 36px;")
        column.addWidget(name)
        column.addWidget(field)
        across.addLayout(column, 1)
        fields.append(field)
    QTimer.singleShot(0, lambda: (fields[0].setFocus(), fields[0].selectAll()))
    if not sheet._run(parent, "Свой размер", f"В пикселях, от {SIDE_MIN} до {SIDE_MAX}. Нечётное округлю до чётного", row, "Создать", "Отмена", art="ask"):
        return None
    try:
        return own_key(*(f.text() for f in fields))
    except ValueError:          # поле оставили пустым
        return None


def ago(when):
    days = (time.time() - when) / 86400
    if days < 1 and time.localtime(when).tm_mday == time.localtime().tm_mday:
        return time.strftime("сегодня в %H:%M", time.localtime(when))
    return time.strftime("%d.%m", time.localtime(when))


class CutPage(FullPage):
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
        self.busy_, self.message, self.typing = {}, "", None
        self.signals = Signals()
        self.signals.imported.connect(self.imported)
        self.signals.art.connect(self.got_art)
        self.signals.task.connect(self.task_step)
        self.signals.done.connect(self.task_done)
        self.engine = Engine(self.project, self)
        self.history = History(self.project)
        self.view, self.ribbon = View(self), Ribbon(self)
        self.shelf, self.props = Shelf(self), Props(self)
        self.modes = voiceparts.Marked(MODES, self.mode, 96)
        self.modes.setParent(self)
        self.modes.changed.connect(self.turn_mode)
        self.back_bar = Bar(self, lambda: [("undo", "undo", "", "Отменить, Ctrl+Z", False, bool(self.history.past)), ("redo", "again", "", "Вернуть, Ctrl+Y", False, bool(self.history.future))])
        self.save = Flat("Сохранить", "down", True, self.export_clicked, 38)
        self.save.setParent(self)
        self.play_bar = Bar(self, lambda: [("home", "cut:home", "", "В начало", False, True), ("prev", "cut:prev", "", "Кадр назад, ←", False, True), ("play", "cut:pause" if self.engine.playing else "play", "", "Играть, пробел", False, bool(self.project.clips)),
                                           ("next", "cut:nxt", "", "Кадр вперёд, →", False, True), ("end", "cut:end", "", "В конец", False, True)], 40)
        chosen = lambda: self.project.get(self.ribbon.selected)
        self.edit_bar = Bar(self, lambda: [("split", "scissors", "Разрезать" if self.width() > 1150 and self.mode != "reel" else "", "Разрезать у головки, S", False, bool(self.project.clips)), ("delete", "bin", "", "Удалить и сомкнуть, Delete", False, chosen() is not None),
                                           ("copy", "copy", "", "Копия рядом, Ctrl+D", False, chosen() is not None), ("freeze", "cut:snow", "", "Стоп-кадр, F", False, self.project.at("main", self.engine.t) is not None)])
        self.smart_bar = Bar(self, lambda: [("say", "cut:word", "Слова" if self.mode == "table" else "", "Монтаж текстом", self.shelf.key == "say" and (self.mode != "film" or self.drawer), True), ("tight", "wavy", "", "Убрать паузы и «эм»", False, True),
                                            ("caps", "cut:caps", "Субтитры" if self.mode == "table" else "", "Субтитры по словам", captions.state(self.project)["on"], True)])
        self.look_bar = Bar(self, lambda: [("zones", "cut:zones", "", "Что закроет приложение, G", self.view.guides, True), ("magnet", "cut:magnet", "", "Магнит, N", self.magnet, True),
                                           ("zout", "cut:zout", "", "Мельче", False, True), ("fit", "cut:fit", "", "Весь ролик", False, True), ("zin", "plus", "", "Крупнее", False, True)])
        for bar in (self.back_bar, self.play_bar, self.edit_bar, self.smart_bar, self.look_bar):
            bar.pressed.connect(self.act)
        self.grips = {k: Grip(self, k) for k in "lrh"}
        self.start = Start(self)
        self.start.born.connect(self.new)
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
        self.engine.redraw.connect(self.view.update)
        self.engine.moved.connect(self.head_moved)
        self.engine.state.connect(lambda _: self.play_bar.update())
        self.engine.broken.connect(lambda path: self.say(f"Не открывается: {os.path.basename(path)}"))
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
        self.back_bar.fit()
        x = w - SIDE - self.save.width()
        self.save.move(x, TOP + 1)
        self.back_bar.move(x - 8 - self.back_bar.width(), TOP + 1)
        self.modes.move(max(SIDE + 230, min((w - self.modes.width()) // 2, self.back_bar.x() - self.modes.width() - 12)), TOP + 1)
        if start:
            return
        size, top, low = self.sizes[self.mode], TOP + 54, h - 18
        for bar in (self.play_bar, self.edit_bar, self.smart_bar, self.look_bar):
            bar.fit()
        most = max(LIMITS["h"][0], h - top - 330)
        ribbon = min(size["h"], most)
        self.ribbon.side = 16 if self.mode == "film" else 44
        self.ribbon.over_bar = self.mode != "film"
        self.view.radius = 24.0
        mode, floating = self.mode, self.mode == "film"
        self.shelf.folded, self.props.floating = floating and not self.drawer, floating
        if mode == "reel":                                  # кадр справа во всю высоту
            tall = low - top
            wide = min(round(tall * self.project.size[0] / self.project.size[1]), round(w * .42))
            self.view.setGeometry(w - SIDE - wide, top, wide, tall)
            right = w - SIDE - wide - GAP
        else:
            right = w - SIDE
        tape = low - ribbon
        tools = tape - 46
        self.ribbon.setGeometry(SIDE, tape, right - SIDE, ribbon)
        self.edit_bar.move(SIDE, tools)
        self.look_bar.move(right - self.look_bar.width(), tools)
        if mode == "table":
            l, r, floor = size["l"], min(size["r"], w // 3), tools - 8
            self.shelf.setGeometry(SIDE, top, l, floor - top)
            self.props.setGeometry(w - SIDE - r, top, r, floor - top)
            left, wide = SIDE + l + GAP, w - 2 * SIDE - l - r - 2 * GAP
            self.view.setGeometry(left, top, wide, floor - top - 46)
            self.play_bar.move(left + (wide - self.play_bar.width()) // 2, floor - 40)
            self.clock_at = QRectF(left + 4, floor - 40, 150, 40)
            self.smart_bar.move(SIDE + (right - SIDE - self.smart_bar.width()) // 2, tools)
            self.grips["l"].setGeometry(SIDE + l - 1, top + 30, GAP + 2, floor - top - 60)
            self.grips["r"].setGeometry(w - SIDE - r - GAP - 1, top + 30, GAP + 2, floor - top - 60)
        elif mode == "film":
            self.view.setGeometry(SIDE + 60, top, w - 2 * SIDE - 60, tools - 8 - top)
            high = min(6 * 46 + 6, tools - 16 - top)
            self.shelf.setGeometry(SIDE, top, 50 if self.shelf.folded else size["l"], high if self.shelf.folded else tools - 8 - top)
            r = min(size["r"], w // 3)
            self.props.setGeometry(w - SIDE - r - 12, top + 12, r, min(430, tools - 32 - top))
            self.play_bar.move((w - self.play_bar.width()) // 2 - 40, tools - 1)
            self.clock_at = QRectF(self.play_bar.geometry().right() + 12, tools, 150, 38)
            self.smart_bar.move(self.look_bar.x() - 8 - self.smart_bar.width(), tools)
        else:
            floor, l = tools - 48, min(size["l"], (right - SIDE) // 2)
            self.shelf.setGeometry(SIDE, top, l, floor - top)
            self.props.setGeometry(SIDE + l + GAP, top, right - SIDE - l - GAP, floor - top)
            self.play_bar.move(SIDE + (right - SIDE - self.play_bar.width()) // 2, floor + 5)
            self.clock_at = QRectF(SIDE + 4, floor + 5, 150, 40)
            self.smart_bar.move(self.edit_bar.geometry().right() + 9, tools)
            self.grips["l"].setGeometry(SIDE + l - 1, top + 30, GAP + 2, floor - top - 60)
        self.grips["h"].setGeometry(SIDE + 80, tape - 8, right - SIDE - 160, 8)
        for key, grip in self.grips.items():
            grip.setVisible(key == "h" or mode == "table" or key == "l" and mode == "reel")
            grip.raise_()
        self.props.setVisible(not floating or self.project.get(self.ribbon.selected) is not None)
        if floating:
            self.shelf.raise_()
            self.props.raise_()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, self.modes.x() - SIDE - 70)
        if self.starting or not hasattr(self, "clock_at"):
            return
        text(p, self.clock_at, tall_time(self.engine.t, True), 16, T["fg"], 800, True, LEFT)
        wide = QFontMetricsF(face(16, 800, True)).horizontalAdvance(tall_time(self.engine.t, True))
        text(p, self.clock_at.adjusted(wide + 9, 1, 0, 0), "из " + tall_time(self.project.duration(), True), 12, T["mu"], 500, align=LEFT)

    def status(self):
        if self.message:
            return self.message
        if self.work.running:
            return f"{self.work.caption or 'Собираю ролик'}, {round(self.work.share * 100)}%"
        if self.busy_:
            _, (share, words) = next(reversed(self.busy_.items()))
            return f"{words}, {round(share * 100)}%"
        if self.starting:
            return "Проекты сохраняются сами"
        return f"{self.one['name'] or shelfstore.title(self.one)}, {FORMATS[self.project.fmt][0]}×{FORMATS[self.project.fmt][1]}, сохранено"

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
        for item in (self.view, self.ribbon, self.shelf, self.props, self.play_bar, self.edit_bar, self.smart_bar, self.look_bar, *self.grips.values(), self.back_bar, self.save):
            item.setVisible(not on)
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
            self.say("Не нашёл файлы: " + ", ".join(os.path.basename(g) for g in gone[:3]))

    def new(self, fmt):
        self.use(shelfstore.fresh(fmt))
        if fmt == "9:16" and self.mode != "reel" and "cut_mode" not in self.box.host.settings:
            self.modes.select("reel")

    def open(self, ident):
        try:
            self.use(shelfstore.load(ident))
        except (OSError, ValueError):
            self.say("Этот проект не открывается")

    def forget(self, ident):
        from ..llm.sure import Ask
        name = next((r[1] for r in self.start.rows if r[0] == ident), "проект")
        Ask(self.window(), f"Удалить «{name}»?", ["Сами видео и фото останутся на месте"], on_yes=lambda: self.melt_project(ident))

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
        info = self.library.get(clip.path)
        return os.path.splitext(info["title"] if info else clip.name)[0]

    def take(self, paths, where=None):
        """Разобрать файлы в стороне. where — (дорожка, секунда), если их бросили на ленту."""
        paths = [p for p in paths if p.lower().endswith(FILES) or p.lower().endswith(shelfstore.EXT)]
        if not paths:
            return self.say("Нужны видео, фото или музыка")
        if paths[0].lower().endswith(shelfstore.EXT):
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
                pass                                            # без миниатюры клип всё равно работает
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
        rows = [("Вставить у головки", lambda: self.insert_many(paths), sign("plus"))]
        if not many and self.library[path]["kind"] != "audio":
            rows.append(("Положить поверх", lambda: self.put(path, "over", self.engine.t), sign("image")))
        rows.append(("Убрать из материалов", lambda: self.throw(paths), sign("bin")))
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
        if info["kind"] == "audio":
            track = track if sort(track) == "sound" else "sound"
            free = next((name for name in (track, "sound", "sound2") if self.project.free_start(name, t, min(1.0, info["length"])) == q(t)), track)
            clip = self.project.add(info, free, t)
            if total and clip.end > total:                      # музыка не длиннее ролика и мягко затихает
                clip.dur = q(max(1.0, total - clip.start))
                clip.fade_out = min(1.5, clip.dur / 3)
        elif sort(track) == "over":
            free = next((name for name in (track, "over", "over2") if self.project.free_start(name, t, 1.0) == q(t)), track)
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
        if rebuild:
            self.engine.refresh()
        else:
            self.engine.sync()
        if panels:
            self.props.build(self.ribbon.selected if self.project.get(self.ribbon.selected) else None)
            if self.shelf.key != "film":
                self.shelf.build()
            self.props.setVisible(not self.starting and (self.mode != "film" or self.props.clip is not None))
        for bar in (self.back_bar, self.edit_bar, self.smart_bar, self.play_bar):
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
        if self.shelf.key in ("fx", "trans"):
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

    def chosen(self):
        return self.project.get(self.ribbon.selected) or self.project.at("main", self.engine.t)

    def act(self, key):
        getattr(self, "do_" + key)()

    def do_play(self):
        if self.project.clips:
            self.engine.toggle()

    def do_home(self):
        self.scrub(0.0)
        self.ribbon.offset = 0.0

    def do_end(self):
        self.scrub(self.project.duration())

    def do_prev(self):
        self.scrub(self.engine.t - 1 / FPS)

    def do_next(self):
        self.scrub(self.engine.t + 1 / FPS)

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

    def do_split(self):
        clip, t = self.project.get(self.ribbon.selected), self.engine.t
        if clip is None or not clip.covers(t):
            clip = self.project.at("main", t)
        right = clip and self.project.split(clip.id, t)
        if not right:
            return self.say("Поставь головку внутрь клипа")
        self.ribbon.selected = right.id
        self.commit()

    def do_delete(self):
        clip = self.project.get(self.ribbon.selected)
        if clip is None:
            return self.say("Выбери клип")
        if clip.track == "main":
            self.project.ripple(clip.start, clip.end)
        else:
            self.project.delete(clip.id)
        self.ribbon.selected = None
        self.commit()

    def do_copy(self):
        clip = self.project.get(self.ribbon.selected)
        if clip is None:
            return self.say("Выбери клип")
        if clip.track == "main":
            from dataclasses import asdict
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

    def do_freeze(self):
        clip = self.project.at("main", self.engine.t)
        if not clip or clip.kind != "video":
            return self.say("Стоп-кадр снимается с видео на главной дорожке")
        self.engine.pause()
        t, second = self.engine.t, clip.source_at(self.engine.t)

        def ready(still):
            if self.project.get(clip.id) is None:
                return
            for other in [c for c in self.project.clips if c.track != "main" and not self.project.music(c) and c.start >= t - 1e-6]:
                other.start = q(other.start + 2.0)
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
        self.view.guides = not self.view.guides
        self.view.update()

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
        if clip is None:
            return
        setattr(clip, key, round(value, 3) if isinstance(value, float) else value)
        if key == "volume":
            self.engine.sync()
        self.touched()
        self.ribbon.update()
        self.settle.start()

    def toggle(self, ident, key):
        clip = self.project.get(ident)
        setattr(clip, key, not getattr(clip, key))
        self.commit(False)

    def rotate(self, ident):
        clip = self.project.get(ident)
        clip.rotate = (clip.rotate + 90) % 360
        self.commit(False)

    def set_speed(self, ident, speed):
        clip = self.project.get(ident)
        end, main = clip.end, clip.track == "main"
        if self.project.set_speed(ident, speed):
            shift = q(clip.end - end)
            for other in self.project.clips if main else ():
                if other.track in LAYERS and other.start >= end - 1e-6:
                    other.start = q(max(0.0, other.start + shift))
            self.commit()

    def set_anim(self, ident, side, key):
        clip = self.project.get(ident)
        setattr(clip, "anim_" + side, key)
        self.commit(False)
        if key:
            self.engine.seek(max(0.0, clip.start if side == "in" else clip.end - clip.anim_out_dur - .2))
            self.engine.play()

    def detach(self, ident):
        made = self.project.detach_sound(ident)
        if not made:
            return self.say("На дорожке звука в этом месте занято")
        self.ribbon.selected = made.id
        self.commit()

    def tint_target(self):
        clip = self.project.get(self.ribbon.selected)
        return clip if clip and clip.kind in ("video", "image") else self.project.at("main", self.engine.t)

    def sample_of(self, clip):
        thumbs = self.art_of(clip)[0] if clip else None
        return thumbs[0] if thumbs else ghost("image")

    def set_mood(self, key, ident=None):
        clip = self.project.get(ident) if ident else self.tint_target()
        if clip is None:
            return self.say("Сначала положи клип на ленту")
        clip.bright, clip.contrast, clip.sat, clip.warm = next(m[2] for m in colour.MOODS if m[0] == key)
        self.commit(False)

    def mood_all(self):
        source = self.tint_target()
        if source is None:
            return self.say("Сначала положи клип на ленту")
        for clip in self.project.clips:
            if clip.kind in ("video", "image"):
                clip.bright, clip.contrast, clip.sat, clip.warm = source.bright, source.contrast, source.sat, source.warm
        self.commit(False)
        self.say("Весь ролик в одном цвете")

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
        clip.join = key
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
        for clip in self.project.on("main")[1:]:
            clip.join, clip.join_dur = source.join, source.join_dur
        self.commit(False)
        self.say("Переход стоит на всех стыках")

    # --- титры ------------------------------------------------------------------------------------
    def redraw_title(self, clip):
        info = titles.render(clip.text or " ", clip.look, self.project.size, shelfstore.cache())
        clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]

    def refresh_titles(self):
        """Картинки надписей под нынешний кадр: их могли почистить из кэша."""
        for clip in self.project.clips:
            if clip.kind == "text":
                try:
                    self.redraw_title(clip)
                except OSError:
                    self.say("Титры не рисуются: проверь место на диске")
        self.history.now = self.project.to_json() if not self.history.past and not self.history.future else self.history.now

    def add_title(self, preset="title"):
        self.engine.pause()
        look = titles.look(preset)
        try:
            info = titles.render("Твой текст", look, self.project.size, shelfstore.cache())
        except OSError as error:
            return self.say(str(error))
        t = min(self.engine.t, max(0.0, self.project.duration() - .5))
        track = next((name for name in ("text", "text2") if self.project.free_start(name, t, 3.0) == q(t)), "text")
        clip = self.project.add(info, track, t, dur=3.0)
        clip.text, clip.look, clip.y = "Твой текст", look, next(p[3] for p in titles.PRESETS if p[0] == preset)
        clip.anim_in, clip.anim_out, clip.anim_in_dur, clip.anim_out_dur = "pop", "fade", .45, .25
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
        self.project.captions = {**captions.state(self.project), **changes}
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
            self.project.speech.update(found)
            self.commit(False)
            self.say(f"Расслышал слов: {sum(map(len, found.values()))}")
            if then:
                then()
        self.work_on("speech", "Слушаю речь", run, ready)

    def tighten(self):
        places, seconds = self.project.tighten()
        if not places:
            return self.say("Пауз и «эм» больше нет")
        self.commit()
        self.say(f"Убрал мест: {places}, ролик короче на {seconds:.1f} с".replace(".", ",", 1))

    def cut_words(self, a, b):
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
                if self.project.music(clip) and clip.start >= a - .32 and clip.end <= b + .37 and clip.volume > .3:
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
        """Ролик собирается: ход виден на кнопке, в шапке и в островке задач."""
        if self.work.running:
            self.save.setText(f"{round(share * 100)}%, стоп")
            self.lay()

    def on_finished(self, result, error, stopped):
        self.save.setText("Сохранить")
        self.lay()
        made = list(result or [])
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
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        rows = [("Видео, высокое качество", lambda: self.export("high"), sign("play")), ("Видео, обычное", lambda: self.export("normal"), sign("play")), ("Видео, лёгкий файл", lambda: self.export("small"), sign("down")),
                ("Во всех форматах разом", lambda: self.export("normal", True), sign("grid"))]
        if self.project.words():
            rows.append(("Субтитры файлом SRT", self.export_srt, sign("cut:caps")))
        rows.append(("Проект файлом", self.export_project, sign("save")))
        self.menu = menu(self, rows)
        self.menu.popup(self.save.mapToGlobal(QPoint(self.save.width() - self.menu.sizeHint().width(), self.save.height() + 6)))

    def file_name(self):
        name = "".join(c for c in (self.one["name"] or shelfstore.title(self.one)) if c.isalnum() or c in " ._-").strip()
        return name or "Ролик"

    def export(self, quality, every=False):
        if every:
            target = QFileDialog.getExistingDirectory(self, "Куда сложить ролики", self.home())
        else:
            target, _ = QFileDialog.getSaveFileName(self, "Куда сохранить ролик", convert.free_path(self.home(), self.file_name(), "mp4"), "Видео MP4 (*.mp4)")
        if target:
            self.make(target, quality, every)

    def make(self, target, quality="normal", every=False):
        """Собрать ролик. Пока он собирается, монтировать можно дальше."""
        self.engine.pause()
        self.settle.stop()
        self.commit(False, False)
        self.refresh_titles()
        snapshot, name, cache = self.project.to_json(), self.file_name(), shelfstore.cache()

        def run(say, stop):
            made, formats = [], [f for f, _, _ in FRAMES] if every else [None]
            for n, fmt in enumerate(formats):
                project = Project.from_json(snapshot)
                out = target if target.lower().endswith(".mp4") else target + ".mp4"
                if fmt:
                    project.fmt = fmt
                    for clip in project.clips:
                        if clip.kind == "text":
                            info = titles.render(clip.text or " ", clip.look, project.size, cache)
                            clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]
                        elif clip.track == "main":
                            clip.fill = True                    # чужой формат: кадр заполняем, полос по краям не будет
                    out = convert.free_path(target, f"{name} {fmt.replace(':', 'x')}", "mp4")
                try:
                    export.render(project, out, quality, lambda share: say((n + share) / len(formats), "Собираю ролик"), stop)
                except pdfmaker.Cancelled:
                    raise toolwork.Cancelled() from None
                except convert.Failed as problem:
                    raise toolwork.Failed(str(problem)) from None
                made.append(out)
            return made

        self.work.start(run)
        self.save.setText("0%, стоп")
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
        rows = [("Разрезать у головки", self.do_split, sign("scissors")), ("Копия рядом", self.do_copy, sign("copy"))]
        if clip.kind == "video" and clip.sound:
            rows.append(("Звук отдельной дорожкой", lambda: self.detach(ident), sign("vol")))
        if clip.track == "main":
            rows.append(("Поверх других", lambda: self.lift(ident), sign("image")))
        rows.append(("Удалить и сомкнуть" if clip.track == "main" else "Удалить", self.do_delete, sign("bin")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def lift(self, ident):
        """С главной дорожки на слой поверх."""
        clip = self.project.get(ident)
        info = self.library.get(clip.path)
        if info is None or len(self.project.on("main")) < 2:
            return self.say("На главной дорожке должен остаться хотя бы один клип")
        start, src, dur = clip.start, clip.src, clip.dur * clip.speed
        self.project.ripple(clip.start, clip.end)
        made = self.project.add(info, "over", start, src, dur)
        self.ribbon.selected = made.id
        self.commit()

    def format_menu(self, at):
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        rows = [(f"{name}, {FORMATS[key][0]}×{FORMATS[key][1]}", lambda key=key: self.set_format(key), sign("ok" if key == self.project.fmt else "crop")) for key, name, _ in FRAMES]
        mine = own_size(self.project.fmt)
        rows.append(("Свой размер" + (", {}×{}".format(*mine) if mine else "…"), self.own_format, sign("ok" if mine else "edit")))
        rows.append(("Переименовать", self.rename, sign("edit")))
        self.menu = menu(self, rows)
        self.menu.popup(at)

    def rename(self):
        from ..viewers import sheet
        words, ok = sheet.text(self, "Как назвать ролик", "Имя", self.one["name"] or shelfstore.title(self.one))
        if ok:
            self.one["name"] = words.strip()[:60]
            self.saver.start()
            self.update()

    def own_format(self):
        made = ask_size(self, self.project.fmt if own_size(self.project.fmt) else self.box.host.settings.get("cut_custom"))
        if made:
            self.box.host.set_option("cut_custom", made)
            self.set_format(made)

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
        key, code, mods = letter(event), event.key(), event.modifiers()
        shift, ctrl = bool(mods & Qt.ShiftModifier), bool(mods & Qt.ControlModifier)
        if ctrl:
            action = {"Z": self.do_redo if shift else self.do_undo, "Y": self.do_redo, "D": self.do_copy, "E": self.export_clicked, "S": self.export_project}.get(key)
        elif code == Qt.Key_Space or key == "K":
            action = self.do_play
        elif key == "L":
            action = lambda: self.engine.play(2.0 if self.engine.playing else 1.0)
        elif key == "J":
            action = lambda: self.scrub(self.engine.t - 1)
        elif code in (Qt.Key_Delete, Qt.Key_Backspace):
            action = self.do_delete
        elif code in (Qt.Key_Left, Qt.Key_Right):
            action = lambda: self.scrub(self.engine.t + (1.0 if shift else 1 / FPS) * (1 if code == Qt.Key_Right else -1))
        elif code in (Qt.Key_Up, Qt.Key_Down):
            action = lambda: self.jump(1 if code == Qt.Key_Down else -1)
        elif code == Qt.Key_Home:
            action = self.do_home
        elif code == Qt.Key_End:
            action = self.do_end
        elif code == Qt.Key_Escape and self.ribbon.selected is not None:
            action = lambda: self.pick(None)
        else:
            action = {"S": self.do_split, "Q": lambda: self.trim_here("a"), "W": lambda: self.trim_here("b"), "M": self.marker, "F": self.do_freeze, "N": self.do_magnet, "G": self.do_zones, "T": self.add_title}.get(key)
        if action:
            action()
            for bar in (self.look_bar, self.play_bar):
                bar.update()
        else:
            super().keyPressEvent(event)

    def jump(self, way):
        t = self.engine.t
        points = [p for p in {*self.project.joints(), *(m[0] for m in self.project.markers)} if (p - t) * way > .5 / FPS]
        if points:
            self.scrub(min(points) if way > 0 else max(points))

    def trim_here(self, edge):
        """Q и W: отрезать клип до головки или после неё, лента смыкается."""
        clip, t = self.project.at("main", self.engine.t), self.engine.t
        if clip is None:
            return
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
        if self.starting:
            return False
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
        if hasattr(self, "engine"):
            self.engine.pause()
        super().hideEvent(event)

    def shutdown(self):
        self.work.cancel()
        if getattr(self, "finder", None) is not None:
            self.finder.leave()
        for _, stop in getattr(self, "waiting", {}).values():
            stop.set()
        self.saver.stop()
        self.settle.stop()
        if not self.starting:
            self.store()
        self.engine.close()
