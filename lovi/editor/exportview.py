"""Окно экспорта: слева кадр, имя и папка, справа все настройки, внизу вес и кнопки."""
import os

from PySide6.QtCore import QEasingCurve, QRectF, QRegularExpression, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import convert
from ..hotkey import art
from ..hotkey.panel import LEFT
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, reduced_motion
from .export import CRF
from .model import FORMATS, RATES
from .ribbon import tall_time
from .theme import Flat, Flip, dark, radius, scroller, strict

KINDS = (("h264", "MP4"), ("hevc", "HEVC"), ("prores", "ProRes"), ("gif", "GIF"))
ABOUT = {"h264": "Открывается везде: соцсети, телефон, телевизор", "hevc": "Вдвое легче MP4, собирается дольше",
         "prores": "Для монтажа в другой программе, файл .mov очень тяжёлый", "gif": "Картинка без звука, шириной до 640"}
SIZES = (("own", "Как есть"), (720, "720p"), (1080, "1080p"), (1440, "2K"), (2160, "4K"))
LOOKS = ("high", "normal", "small")
QUICK = (8, 12, 16, 25, 50)                              # Мбит/с в один щелчок
BITS = {"high": .13, "normal": .085, "small": .04}      # бит на точку в кадр: для прикидки веса


def sized(size, side):
    """Кадр с короткой стороной side и теми же пропорциями."""
    wide, high = size
    if side == "own":
        return wide, high
    k = side / min(wide, high)
    return round(wide * k / 2) * 2, round(high * k / 2) * 2


def weight(size, fps, seconds, kind, look, rate=None, audio=192):
    """Примерный вес файла в байтах. Сложная картинка весит больше, ровная меньше."""
    wide, high = size
    if kind == "prores":
        return wide * high * fps * seconds * 3.5 / 8
    if kind == "gif":
        k = min(1.0, 640 / wide)
        return wide * k * high * k * 15 * seconds * 1.6 / 8
    bits = wide * high * fps * BITS[look] * (.55 if kind == "hevc" else 1.0)
    return ((rate * 1_000_000 if rate else bits) + audio * 1000) * seconds / 8


def heft(number):
    mega = number / 2 ** 20
    if mega >= 1000:
        return f"{mega / 1024:.1f} ГБ".replace(".", ",")
    return f"{mega:.0f} МБ" if mega >= 10 else f"{max(mega, .1):.1f} МБ".replace(".", ",")


class Chips(QWidget):
    """Варианты в ряд, выбранный залит."""
    picked = Signal(object)

    def __init__(self, options, now):
        super().__init__()
        self.options, self.now, self.hot = list(options), now, None
        self.setFixedHeight(28)
        self.setMouseTracking(True)

    def cells(self):
        size = QFontMetricsF(face(12, 600))
        words = [size.horizontalAdvance(name) for _, name in self.options]
        spare = (self.width() - sum(words) - 4 * (len(words) - 1)) / len(words)
        out, x = [], 0.0
        for (key, name), wide in zip(self.options, words):
            wide += max(6.0, min(22.0, spare))
            out.append((key, name, QRectF(x, 0, wide, 28)))
            x += wide + 4
        return out

    def offer(self, options, now):
        self.options, self.now = list(options), now
        self.update()

    def hit(self, at):
        return next((key for key, _, box in self.cells() if box.contains(at)), None)

    def mouseMoveEvent(self, event):
        self.hot = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if self.hot is not None else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        key = self.hit(event.position())
        if key is not None:
            self.now = key
            self.update()
            self.picked.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        for key, name, box in self.cells():
            on = key == self.now
            p.setPen(Qt.NoPen if on else QPen(QColor(T["mu" if key == self.hot else "line"]), 1))
            p.setBrush(QColor(T["ac"]) if on else Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), radius(7), radius(7))
            text(p, box, name, 12, T["on" if on else "fg"], 600)


class Label(QWidget):
    def __init__(self, words, icon="", dim=False):
        super().__init__()
        self.words, self.icon, self.dim = words, icon, dim
        self.setFixedHeight(20)

    def put(self, words):
        self.words = words
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        left = 0
        if self.icon:
            art.sign(p, self.icon, QRectF(0, 3, 14, 14), T["mu"], 1.8)
            left = 20
        box = QRectF(left, 0, self.width() - left, 20)
        text(p, box, self.words, 11 if self.dim else 12, T["mu"] if self.dim else T["fg"], 500 if self.dim else 700, align=LEFT, elide=True)


class Poster(QWidget):
    """Кадр у головки и под ним коротко, что получится."""

    def __init__(self, shot):
        super().__init__()
        self.shot, self.words = shot, ""
        self.setFixedHeight(190)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, radius(8), radius(8))
        p.fillPath(shape, QColor("#000000"))
        if not self.shot.isNull():
            ratio = self.shot.devicePixelRatio()
            w, h = self.shot.width() / ratio, self.shot.height() / ratio
            k = min(box.width() / w, (box.height() - 24) / h)
            p.drawPixmap(QRectF((box.width() - w * k) / 2, (box.height() - 24 - h * k) / 2, w * k, h * k), self.shot, QRectF(self.shot.rect()))
        text(p, QRectF(0, box.height() - 24, box.width(), 22), self.words, 11, T["mu"], 600)


class Export(QWidget):
    """Затемнение на всю страницу и карточка посередине. Щелчок мимо или Esc закрывают."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.show_at = page, 0.0
        project = page.project
        self.choice = {"kind": "h264", "side": "own", "fps": project.fps, "look": "normal", "mbps": 16.0, "cbr": False, "audio": 192,
                       "deep": any((c.grade or {}).get("cam") or c.hdr for c in project.clips), "part": False, "every": False, "srt": False, "mp3": False, "cover": False}
        self.folder = page.home()
        self.setFocusPolicy(Qt.StrongFocus)
        with dark():
            self.name = QLineEdit(page.file_name())
            self.name.setFixedHeight(30)
            self.name.setStyleSheet(f"QLineEdit {{ background: {T['bg']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 7px; padding: 0 10px; font-size: 13px; }}"
                                    f"QLineEdit:focus {{ border-color: {T['mu']}; }}")
        self.card = QWidget(self)
        outer = QVBoxLayout(self.card)
        outer.setContentsMargins(20, 52, 20, 16)
        outer.setSpacing(12)
        middle = QHBoxLayout()
        middle.setSpacing(18)
        self.side = QWidget()
        self.side.setFixedWidth(250)
        left = QVBoxLayout(self.side)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        page.view.clean = True                  # кадр без ручек выделения
        self.poster = Poster(page.view.grab())
        page.view.clean = False
        self.where = Label("", "cut:folder", True)
        move = Flat("Другая папка", "cut:folder", False, self.choose, 28)
        left.addWidget(self.poster)
        left.addSpacing(4)
        left.addWidget(Label("Имя файла", "cut:text"))
        left.addWidget(self.name)
        left.addWidget(self.where)
        left.addWidget(move, 0, Qt.AlignLeft)
        left.addStretch()
        middle.addWidget(self.side)
        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 10, 0)
        rows.setSpacing(5)

        def chips(title, icon, key, options):
            head, row = Label(title, icon), Chips(options, self.choice[key])
            row.picked.connect(lambda value: self.put(key, value))
            rows.addWidget(head)
            rows.addWidget(row)
            rows.addSpacing(5)
            return head, row

        chips("Формат", "cut:film", "kind", KINDS)
        self.about = Label("", "", True)
        rows.insertWidget(rows.count() - 1, self.about)
        self.size_rows = chips("Разрешение", "cut:crop", "side", SIZES)
        self.fps_rows = chips("Кадров в секунду", "clock", "fps", [(n, str(n)) for n in RATES])
        self.look_rows = chips("Видео: качество", "cut:fx", "look", self.looks("h264"))
        self.rate_note = Label("", "", True)
        rows.insertWidget(rows.count() - 1, self.rate_note)
        self.custom = QWidget()
        own = QVBoxLayout(self.custom)
        own.setContentsMargins(0, 0, 0, 5)
        own.setSpacing(5)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        with dark():
            self.mbps = QLineEdit("16")
            self.mbps.setFixedSize(58, 28)
            self.mbps.setAlignment(Qt.AlignCenter)
            self.mbps.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{1,3}([.,][0-9])?"), self.mbps))
            self.mbps.setStyleSheet(self.name.styleSheet().replace("0 10px", "0 4px"))
        unit = Label("Мбит/с", "", True)
        unit.setFixedWidth(46)
        self.quick = Chips([(n, str(n)) for n in QUICK], 16)
        self.quick.picked.connect(lambda n: self.mbps.setText(str(n)))
        self.mbps.textChanged.connect(self.typed)
        line.addWidget(self.mbps)
        line.addWidget(unit)
        line.addWidget(self.quick, 1)
        own.addLayout(line)
        self.mode = Chips([(False, "VBR, пики до ×1,5"), (True, "CBR, ровный поток")], False)
        self.mode.picked.connect(lambda value: self.put("cbr", value))
        own.addWidget(self.mode)
        rows.addWidget(self.custom)
        self.audio_rows = chips("Звук AAC, кбит/с", "cut:music", "audio", [(n, str(n)) for n in (128, 192, 256, 320)])
        rows.addWidget(Label("Что сохранить", "cut:export"))
        self.span_words = Label("", "", True)
        span = project.span()
        self.flips = {}
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(0)
        offers = [("part", "Только отрезок", bool(span)), ("every", "Все форматы разом", True), ("mp3", "Звук отдельно, MP3", True),
                  ("cover", "Обложка из кадра", True), ("deep", "10 бит 4:2:2", True), ("srt", "Субтитры SRT", bool(project.words()))]
        for n, (key, words, can) in enumerate(o for o in offers if o[2] or o[0] == "part"):
            flip = Flip(words, bool(self.choice.get(key)), lambda on, key=key: self.put(key, on))
            flip.setEnabled(can)
            self.flips[key] = flip
            grid.addWidget(flip, n // 2, n % 2)
        rows.addLayout(grid)
        cuts = QHBoxLayout()
        cuts.setContentsMargins(0, 0, 0, 0)
        cuts.setSpacing(6)
        for words, icon, slot in (("Начало здесь", "cut:home", page.do_in), ("Конец здесь", "cut:end", page.do_out), ("Сбросить", "cut:undo", page.clear_points)):
            cuts.addWidget(Flat(words, icon, False, lambda _=False, slot=slot: self.mark(slot), 28))
        cuts.addStretch()
        rows.addWidget(self.span_words)
        rows.addLayout(cuts)
        rows.addStretch()
        self.area = scroller(body, self.card)
        middle.addWidget(self.area, 1)
        outer.addLayout(middle, 1)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.total = Label("")
        keep = Flat("Проект файлом", "cut:save", False, self.keep_project, 32)
        cancel = Flat("Отмена", "x", False, self.leave, 32)
        self.go = Flat("Экспорт", "cut:export", True, self.start, 32)
        foot.addWidget(keep)
        foot.addWidget(self.total, 1)
        foot.addWidget(cancel)
        foot.addWidget(self.go)
        outer.addLayout(foot)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(190)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.came)
        self.leaving = False
        self.sync()

    # --- выбор ---
    def put(self, key, value):
        self.choice[key] = value
        self.sync()

    @staticmethod
    def looks(kind):
        return [(key, f"CRF {CRF.get(kind, CRF['h264'])[key]}") for key in LOOKS] + [("rate", "Свой битрейт")]

    def typed(self, words):
        try:
            value = float(words.replace(",", "."))
        except ValueError:
            return
        if value > 0:
            self.choice["mbps"] = value
            self.quick.offer(self.quick.options, int(value) if value in QUICK else None)
            self.sync()

    def rate(self):
        c = self.choice
        return (c["mbps"], c["cbr"]) if c["look"] == "rate" and c["kind"] in ("h264", "hevc") else None

    def mark(self, slot):
        slot()
        span = self.page.project.span()
        flip = self.flips["part"]
        flip.setEnabled(bool(span))
        flip.setChecked(bool(span))
        self.choice["part"] = bool(span)
        self.sync()

    def span(self):
        return self.page.project.span() if self.choice["part"] else None

    def size(self):
        return sized(self.page.project.size, self.choice["side"])

    def sync(self):
        c, project = self.choice, self.page.project
        kind, span = c["kind"], self.span()
        seconds = span[1] - span[0] if span else project.duration()
        coded, rate = kind in ("h264", "hevc"), self.rate()
        for widget in (*self.look_rows, *self.audio_rows, self.rate_note):
            widget.setVisible(coded)
        self.custom.setVisible(rate is not None)
        if coded:
            self.look_rows[1].offer(self.looks(kind), c["look"])
            self.rate_note.put("Битрейт задаёшь сам" if rate else
                               f"Постоянное качество, меньше CRF — лучше. Сейчас около {self.flow(seconds)} Мбит/с")
        for head, row in (self.fps_rows,):
            head.setVisible(kind != "gif")
            row.setVisible(kind != "gif")
        self.flips["deep"].setVisible(kind == "hevc")                  # у ProRes 10 бит всегда, у H.264 их не открыть телефоном
        rich = any((c.grade or {}).get("cam") or c.hdr for c in project.clips)
        self.about.put("Есть Log или HDR: вся детализация только в HEVC и ProRes" if rich and kind in ("h264", "gif") else ABOUT[kind])
        marks = project.span()
        self.span_words.put(f"Отрезок {tall_time(marks[0], True)}–{tall_time(marks[1], True)}" if marks else "Отрезок не отмечен. Клавиши I и O тоже работают")
        wide, high = self.size()
        many = 3 if c["every"] else 1
        number = weight((wide, high), 15 if kind == "gif" else c["fps"], seconds, kind, c["look"] if c["look"] in BITS else "normal",
                        rate[0] if rate else None, c["audio"]) * many
        if kind == "hevc" and c["deep"] and not rate:
            number *= 1.3
        self.total.put(f"≈ {heft(number)}, {tall_time(seconds, True)}" + (f", файлов {many}" if many > 1 else ""))
        self.poster.words = f"{wide}×{high}" if not c["every"] else "Все форматы"
        self.poster.update()
        room = self.folder
        home = os.path.expanduser("~")
        self.where.put("~" + room[len(home):] if room.startswith(home) else room)
        self.where.setToolTip(room)

    def flow(self, seconds):
        """Примерный поток видео при CRF, Мбит/с."""
        c = self.choice
        look = c["look"] if c["look"] in BITS else "normal"
        mbps = (weight(self.size(), c["fps"], 1, c["kind"], look, audio=0) * 8) / 1_000_000
        return f"{mbps:.0f}" if mbps >= 10 else f"{mbps:.1f}".replace(".", ",")

    def choose(self):
        found = QFileDialog.getExistingDirectory(self, "Куда сложить", self.folder)
        if found:
            self.folder = found
            self.sync()

    # --- дела ---
    def keep_project(self):
        self.leave()
        self.page.export_project()

    def settings(self):
        """Что передать сборке."""
        c = self.choice
        look = c["look"] if c["look"] in BITS else "normal"
        quality = {"h264": look, "hevc": "hevc", "prores": "prores", "gif": "gif"}[c["kind"]]
        size = self.size()
        return {"quality": quality, "every": c["every"], "part": self.span(),
                "size": size if size != tuple(self.page.project.size) else None,
                "fps": c["fps"] if c["kind"] != "gif" and c["fps"] != self.page.project.fps else None,
                "extras": {key for key in ("mp3", "cover", "srt") if c.get(key) and key in self.flips},
                "crf": CRF[c["kind"]][look] if c["kind"] in CRF and not self.rate() else None,
                "rate": self.rate(), "audio": c["audio"], "deep": c["kind"] == "prores" or c["kind"] == "hevc" and c["deep"]}

    def start(self):
        s = self.settings()
        name = "".join(ch for ch in self.name.text() if ch.isalnum() or ch in " ._-").strip(" .") or self.page.file_name()
        ext = {"prores": "mov", "gif": "gif"}.get(s["quality"], "mp4")
        target = self.folder if s["every"] else convert.free_path(self.folder, name, ext)
        quality, every, part = s.pop("quality"), s.pop("every"), s.pop("part")
        self.leave()
        self.page.make(target, quality, every, part, name=name, **s)

    # --- вид и ход ---
    def open(self):
        self.setGeometry(self.page.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.run(1.0)

    def run(self, to):
        self.fade.stop()
        if reduced_motion():
            return self.came(to)
        self.fade.setStartValue(self.show_at)
        self.fade.setEndValue(to)
        self.fade.start()

    def came(self, value):
        self.show_at = float(value)
        self.lay()
        self.update()
        if self.leaving and self.show_at <= 0:
            self.hide()
            self.deleteLater()

    def leave(self):
        if self.leaving:
            return
        self.leaving = True
        if self.page.sheet is self:
            self.page.sheet = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.card.setEnabled(False)
        self.run(0.0)

    def lay(self):
        if not hasattr(self, "go"):                  # размер могут прислать раньше, чем окно собрано
            return
        wide, high = min(780, self.width() - 32), min(640, self.height() - 24)
        narrow = wide < 660
        self.side.setFixedWidth(200 if narrow else 250)
        self.poster.setFixedHeight(max(96, min(190, high - 310)))
        self.card.setGeometry((self.width() - wide) // 2, (self.height() - high) // 2 + round(14 * (1 - self.show_at)), wide, high)
        self.card.setVisible(self.show_at > .35)

    def resizeEvent(self, _):
        self.lay()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.show_at)
        p.fillRect(self.rect(), QColor(0, 0, 0, 165))
        box = QRectF(self.card.geometry())
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, radius(14), radius(14))
        art.sign(p, "cut:export", QRectF(box.left() + 20, box.top() + 18, 18, 18), T["fg"], 2)
        text(p, QRectF(box.left() + 46, box.top() + 12, 300, 30), "Экспорт", 16, T["fg"], 800, True, LEFT)
        p.fillRect(QRectF(box.left() + 1, box.bottom() - 60, box.width() - 2, 1), QColor(T["line"]))

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.leave()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.leave()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.start()


strict(Chips, Label, Poster, Export, also=("sync",))
