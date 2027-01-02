"""Окно экспорта: слева кадр, сводка и файл, справа вкладки «Видео», «Звук», «Файлы»."""
import os

from PySide6.QtCore import QRectF, QRegularExpression, Qt
from PySide6.QtGui import QColor, QPainterPath, QRegularExpressionValidator
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from .. import convert
from ..toolparts import painter
from .export import CRF
from .model import RATES
from .pick import Dialog, Label, Pick, Table, Tabs, field, row, toggle
from .ribbon import tall_time
from .theme import Flat, Flip, darkened, radius, strict

KINDS = {"h264": ("MP4 · H.264", "открывается везде"), "hevc": ("MP4 · H.265", "вдвое легче"),
         "mkv": ("MKV · H.264", "не бьётся при сбое"), "mkvx": ("MKV · H.265", "архив"),
         "avi": ("AVI · MPEG-4", "старые плееры и экраны"), "prores": ("MOV · ProRes", "для монтажа"), "gif": ("GIF", "без звука")}
CODEC = {"h264": "h264", "hevc": "hevc", "mkv": "h264", "mkvx": "hevc", "avi": "avi", "prores": "prores", "gif": "gif"}
BOX = {"h264": "mp4", "hevc": "mp4", "mkv": "mkv", "mkvx": "mkv", "avi": "avi", "prores": "mov", "gif": "gif"}
SIZES = (("own", "Как в проекте"), (720, "720p"), (1080, "1080p"), (1440, "2K"), (2160, "4K"))
LOOKS = ("high", "normal", "small")
ABOUT_LOOK = {"high": "почти без потерь", "normal": "золотая середина", "small": "лёгкий файл"}
AVI_Q = {"high": 2, "normal": 4, "small": 7}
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
    bits = wide * high * fps * BITS[look] * {"hevc": .55, "avi": 1.7}.get(kind, 1.0)
    return ((rate * 1_000_000 if rate else bits) + audio * 1000) * seconds / 8


def heft(number):
    mega = number / 2 ** 20
    if mega >= 1000:
        return f"{mega / 1024:.1f} ГБ".replace(".", ",")
    return f"{mega:.0f} МБ" if mega >= 10 else f"{max(mega, .1):.1f} МБ".replace(".", ",")


class Poster(QWidget):
    """Кадр у головки."""

    def __init__(self, shot):
        super().__init__()
        self.shot = shot
        self.setFixedHeight(130)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, radius(8), radius(8))
        p.fillPath(shape, QColor("#000000"))
        if not self.shot.isNull():
            ratio = self.shot.devicePixelRatio()
            w, h = self.shot.width() / ratio, self.shot.height() / ratio
            k = min(box.width() / w, box.height() / h)
            p.drawPixmap(QRectF((box.width() - w * k) / 2, (box.height() - h * k) / 2, w * k, h * k), self.shot, QRectF(self.shot.rect()))


class Export(Dialog):
    TITLE, ICON, SIZE = "Экспорт", "cut:export", (780, 520)

    def __init__(self, page):
        super().__init__(page)
        project = page.project
        self.rich = any((c.grade or {}).get("cam") or c.hdr for c in project.clips)
        self.choice = {"kind": "h264", "side": "own", "fps": project.fps, "look": "normal", "mbps": 16.0, "cbr": False,
                       "audio": 192, "deep": self.rich, "part": False, "every": False, "srt": False, "mp3": False, "cover": False}
        self.folder, self.flips, self.rows, self.picks = page.home(), {}, {}, {}
        self.left_column()
        self.tabs = Tabs([("Видео", "cut:film"), ("Звук", "cut:music"), ("Файлы", "cut:save")])
        self.pages = QStackedWidget()
        self.tabs.picked.connect(self.turn)
        self.right.addWidget(self.tabs)
        self.right.addSpacing(4)
        self.right.addWidget(self.pages, 1)
        for build in (self.video_tab, self.audio_tab, self.files_tab):
            one = QWidget()
            lines = QVBoxLayout(one)
            lines.setContentsMargins(0, 0, 0, 0)
            lines.setSpacing(6)
            build(lines)
            lines.addStretch()
            self.pages.addWidget(one)
        keep = Flat("Проект файлом", "cut:save", False, self.keep_project, 32)
        cancel = Flat("Отмена", "x", False, self.leave, 32)
        self.go = Flat("Экспорт", "cut:export", True, self.accept, 32)
        self.foot.addWidget(keep)
        self.foot.addStretch()
        self.foot.addWidget(cancel)
        self.foot.addWidget(self.go)
        self.sync()

    # --- сборка окна ---
    def left_column(self):
        view = self.page.view
        view.clean = True                                # кадр без ручек выделения
        self.poster = Poster(view.grab())
        view.clean = False
        self.table = Table(3)
        self.name = field(self.page.file_name())
        self.where = Label("", "cut:folder", True)
        self.left.addWidget(self.poster)
        self.left.addWidget(self.table)
        self.left.addSpacing(2)
        self.left.addWidget(Label("Имя файла", "cut:text", True))
        self.left.addWidget(self.name)
        self.left.addWidget(self.where)
        self.left.addWidget(Flat("Другая папка", "cut:folder", False, self.choose, 28), 0, Qt.AlignLeft)
        self.left.addStretch()

    def pick(self, lines, key, words, icon, options):
        one = Pick(options, self.choice[key])
        one.picked.connect(lambda value: self.put(key, value))
        self.picks[key], self.rows[key] = one, row(words, icon, one)
        lines.addWidget(self.rows[key])
        return one

    def flip(self, key, words, icon, can=True):
        one = Flip("", bool(self.choice[key]), lambda on: self.put(key, on))
        one.setAccessibleName(words)
        one.setEnabled(can)
        self.flips[key] = one
        return toggle(words, icon, one)

    def video_tab(self, lines):
        self.pick(lines, "kind", "Формат", "cut:film", [(k, *v) for k, v in KINDS.items()])
        self.pick(lines, "side", "Разрешение", "cut:crop", SIZES)
        self.pick(lines, "fps", "Кадров в секунду", "clock", [(n, str(n)) for n in RATES])
        self.pick(lines, "look", "Качество", "cut:fx", self.looks("h264"))
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.mbps = field("16", 72)
        self.mbps.setAlignment(Qt.AlignCenter)
        self.mbps.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{1,3}([.,][0-9])?"), self.mbps))
        self.mbps.textChanged.connect(self.typed)
        line.addWidget(self.mbps)
        line.addWidget(Label("Мбит/с", "", True), 1)
        self.rows["mbps"] = row("Битрейт", "cut:adjust", box)
        lines.addWidget(self.rows["mbps"])
        self.pick(lines, "cbr", "Режим", "cut:trans", [(False, "VBR", "пики до ×1,5"), (True, "CBR", "ровный поток")])
        self.rows["deep"] = self.flip("deep", "10 бит 4:2:2, детализация Log и HDR", "cut:image")
        lines.addWidget(self.rows["deep"])
        self.note = Label("", "", True)
        lines.addWidget(self.note)

    def audio_tab(self, lines):
        self.pick(lines, "audio", "Битрейт звука", "cut:music", [(n, f"{n} кбит/с") for n in (128, 192, 256, 320)])
        self.sound = Label("", "", True)
        lines.addWidget(self.sound)
        lines.addWidget(self.flip("mp3", "Сохранить ещё и MP3", "cut:music"))

    def files_tab(self, lines):
        self.pick(lines, "part", "Что собрать", "cut:split", [(False, "Весь ролик"), (True, "Только отрезок")])
        marks = QWidget()
        buttons = QGridLayout(marks)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(6)
        for n, (words, icon, slot) in enumerate((("Начало здесь", "cut:home", self.page.do_in), ("Конец здесь", "cut:end", self.page.do_out),
                                                ("Сбросить", "cut:undo", self.page.clear_points))):
            buttons.addWidget(Flat(words, icon, False, lambda _=False, slot=slot: self.mark(slot), 28), 0, n)
        buttons.setColumnStretch(3, 1)
        lines.addWidget(marks)
        self.span_words = Label("", "", True)
        lines.addWidget(self.span_words)
        lines.addWidget(self.flip("every", "Все форматы кадра разом", "cut:grid"))
        lines.addWidget(self.flip("cover", "Обложка из кадра", "cut:image"))
        lines.addWidget(self.flip("srt", "Субтитры SRT", "cut:text", bool(self.page.project.words())))

    # --- выбор ---
    def turn(self, index):
        self.close_drop()
        self.pages.setCurrentIndex(index)

    def put(self, key, value):
        self.choice[key] = value
        self.sync()

    @staticmethod
    def looks(kind):
        codec = CODEC[kind]
        marks = {key: f"q {AVI_Q[key]}" if codec == "avi" else f"CRF {CRF.get(codec, CRF['h264'])[key]}" for key in LOOKS}
        return [(key, marks[key], ABOUT_LOOK[key]) for key in LOOKS] + [("rate", "Свой битрейт", "задать цифрой")]

    def typed(self, words):
        try:
            value = float(words.replace(",", "."))
        except ValueError:
            return
        if value > 0:
            self.choice["mbps"] = value
            self.sync()

    def coded(self):
        return self.choice["kind"] not in ("prores", "gif")

    def rate(self):
        c = self.choice
        return (c["mbps"], c["cbr"]) if c["look"] == "rate" and self.coded() else None

    def mark(self, slot):
        slot()
        self.choice["part"] = bool(self.page.project.span())
        self.sync()

    def span(self):
        return self.page.project.span() if self.choice["part"] else None

    def size(self):
        return sized(self.page.project.size, self.choice["side"])

    def flow(self, look):
        """Примерный поток видео при постоянном качестве, Мбит/с."""
        c = self.choice
        mbps = weight(self.size(), c["fps"], 1, CODEC[c["kind"]], look, audio=0) * 8 / 1_000_000
        return f"{mbps:.0f}" if mbps >= 10 else f"{mbps:.1f}".replace(".", ",")

    def sync(self):
        if not hasattr(self, "go"):
            return
        c, project = self.choice, self.page.project
        kind, codec, span, rate = c["kind"], CODEC[c["kind"]], self.span(), self.rate()
        seconds = span[1] - span[0] if span else project.duration()
        look = c["look"] if c["look"] in BITS else "normal"
        if self.coded():
            self.picks["look"].offer(self.looks(kind), c["look"])
        self.picks["part"].offer([(False, "Весь ролик", tall_time(project.duration(), True)), (True, "Только отрезок")], bool(span))
        for key, on in (("look", self.coded()), ("mbps", rate is not None), ("cbr", rate is not None), ("deep", codec == "hevc"), ("fps", kind != "gif"), ("audio", self.coded())):
            self.rows[key].setVisible(on)
        if self.rich and kind not in ("hevc", "mkvx", "prores"):
            self.note.put("Есть Log или HDR: вся детализация только в HEVC и ProRes")
        elif self.coded():
            self.note.put("Битрейт задаёшь сам" if rate else f"Меньше число — лучше картинка. Сейчас около {self.flow(look)} Мбит/с")
        else:
            self.note.put("ProRes 422 HQ, всегда 10 бит" if kind == "prores" else "15 кадров в секунду, шириной до 640")
        self.sound.put("Без сжатия, PCM" if kind == "prores" else "В GIF звука нет" if kind == "gif" else "Кодек MP3" if kind == "avi" else "Кодек AAC")
        marks = project.span()
        self.span_words.put(f"Отрезок {tall_time(marks[0], True)}–{tall_time(marks[1], True)}" if marks else "Отрезок не отмечен. Клавиши I и O тоже работают")
        size = self.size()
        number = weight(size, 15 if kind == "gif" else c["fps"], seconds, codec, look, rate[0] if rate else None, c["audio"])
        if codec == "hevc" and c["deep"] and not rate:
            number *= 1.3
        many = 3 if c["every"] else 1
        self.table.put([("Кадр", "все форматы" if c["every"] else f"{size[0]}×{size[1]}"), ("Длина", tall_time(seconds, True)),
                        ("Вес", f"≈ {heft(number * many)}")])
        home = os.path.expanduser("~")
        self.where.put("~" + self.folder[len(home):] if self.folder.startswith(home) else self.folder)
        self.where.setToolTip(self.folder)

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
        kind, codec = c["kind"], CODEC[c["kind"]]
        look = c["look"] if c["look"] in BITS else "normal"
        quality = codec if codec in ("hevc", "prores", "gif") else look
        size = self.size()
        return {"quality": quality, "box": BOX[kind], "every": c["every"], "part": self.span(),
                "size": size if size != tuple(self.page.project.size) else None,
                "fps": c["fps"] if kind != "gif" and c["fps"] != self.page.project.fps else None,
                "extras": {key for key in ("mp3", "cover", "srt") if c[key]},
                "crf": CRF[codec][look] if codec in CRF and not self.rate() else None,
                "rate": self.rate(), "audio": c["audio"], "deep": codec == "prores" or codec == "hevc" and c["deep"]}

    def accept(self):
        s = self.settings()
        name = "".join(ch for ch in self.name.text() if ch.isalnum() or ch in " ._-").strip(" .") or self.page.file_name()
        target = self.folder if s["every"] else convert.free_path(self.folder, name, s["box"])
        quality, every, part = s.pop("quality"), s.pop("every"), s.pop("part")
        self.leave()
        self.page.make(target, quality, every, part, name=name, **s)


strict(Poster, Export, also=("sync",))
