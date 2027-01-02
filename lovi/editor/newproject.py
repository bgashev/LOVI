"""Окно проекта Cut: название, формат, разрешение, частота кадров, звук и фон.

Всё, что здесь выбирается, действительно доходит до предпросмотра и готового файла."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIntValidator, QPen
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from ..toolparts import painter
from ..widgets import T
from .pick import Dialog, Label, Pick, Table, Tabs, field, row
from .theme import Flat, radius, strict
from .model import BACKS, FORMATS, FPS, RATES, SIDE_MAX, SIDE_MIN, SOUNDS, own_key, own_size

SHAPES = (("9:16", "9:16"), ("16:9", "16:9"), ("1:1", "1:1"), ("4:5", "4:5"), ("led", "LED"), ("own", "Свой"))
RATIO = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1), "4:5": (4, 5)}
QUALITIES = (("720", "720p"), ("1080", "1080p"), ("1440", "1440p"), ("2160", "4K"))
BACK_NAMES = (("black", "Чёрный"), ("graphite", "Графит"), ("white", "Белый"))


def sides(shape, short):
    """Стороны кадра: короткая — short точек, вторая по пропорции."""
    a, b = RATIO[shape]
    return short * a // min(a, b), short * b // min(a, b)


def guess(fmt):
    """Какой формат и какое разрешение уже выбраны у ключа fmt."""
    if fmt == "led":
        return "led", "1080"
    size = FORMATS[fmt]
    for shape in RATIO:
        for short, _ in QUALITIES:
            if sides(shape, int(short)) == size:
                return shape, short
    return "own", "1080"


def key_of(shape, wide, high):
    """Ключ формата для проекта: готовое имя, если размер с ним совпадает."""
    if shape == "led" and (wide, high) == FORMATS["led"]:
        return "led"
    key = next((name for name in ("9:16", "16:9", "1:1") if FORMATS[name] == (wide, high)), None)
    return key or own_key(wide, high)


def remembered(settings, fmt):
    """Заполнение окна для нового ролика: кадры, звук и фон берём с прошлого раза."""
    kept = settings.get("cut_new") if isinstance(settings.get("cut_new"), dict) else {}
    return {"name": "", "fmt": fmt,
            "fps": kept.get("fps") if kept.get("fps") in RATES else FPS,
            "rate": kept.get("rate") if kept.get("rate") in SOUNDS else 48000,
            "back": kept.get("back") if kept.get("back") in BACKS else "black"}


FRAME_LIST = [("9:16", "Вертикальный · 9:16", "Reels, TikTok"), ("16:9", "Широкий · 16:9", "YouTube, кино"), ("1:1", "Квадрат · 1:1", "лента"),
              ("4:5", "Портрет · 4:5", "посты"), ("led", "LED-экран", "1280×720"), ("own", "Свой размер", "любые стороны")]
FILL = {"black": "#000000", "graphite": "#2a2a2e", "white": "#f2f2f4"}


class Shape(QWidget):
    """Кадр будущего ролика в настоящих пропорциях и цветом его фона."""

    def __init__(self):
        super().__init__()
        self.size_now, self.back = (1920, 1080), "black"
        self.setFixedHeight(150)

    def put(self, size, back):
        self.size_now, self.back = size, back
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(box, radius(8), radius(8))
        wide, high = self.size_now
        k = min((box.width() - 28) / wide, (box.height() - 24) / high)
        frame = QRectF(0, 0, wide * k, high * k)
        frame.moveCenter(box.center())
        p.setPen(QPen(QColor(T["mu"]), 1.4))
        p.setBrush(QColor(FILL.get(self.back, "#000000")))
        p.drawRoundedRect(frame, 5, 5)


class Setup(Dialog):
    """Окно нового ролика или его параметров: то же устройство, что у экспорта."""
    ICON, SIZE = "cut:plus", (740, 470)

    def __init__(self, page, start, fresh, done):
        self.TITLE = "Новый ролик" if fresh else "Параметры ролика"
        super().__init__(page)
        self.done = done
        self.shape, self.short = guess(start["fmt"])
        wide, high = FORMATS[start["fmt"]]
        self.frame, self.table = Shape(), Table(3)
        self.name = field(start["name"])
        self.name.setAccessibleName("Название")
        self.name.setPlaceholderText("Из первого файла")
        self.name.setMaxLength(80)
        self.left.addWidget(self.frame)
        self.left.addWidget(self.table)
        self.left.addSpacing(2)
        self.left.addWidget(Label("Название", "cut:text", True))
        self.left.addWidget(self.name)
        self.left.addStretch()

        self.tabs, pages = Tabs([("Кадр", "cut:film"), ("Звук", "cut:music")]), QStackedWidget()
        self.tabs.picked.connect(lambda n: (self.close_drop(), pages.setCurrentIndex(n)))
        self.right.addWidget(self.tabs)
        self.right.addSpacing(4)
        self.right.addWidget(pages, 1)
        frame_page, sound_page = QWidget(), QWidget()
        lines, sounds = QVBoxLayout(frame_page), QVBoxLayout(sound_page)
        for one in (lines, sounds):
            one.setContentsMargins(0, 0, 0, 0)
            one.setSpacing(6)
        pages.addWidget(frame_page)
        pages.addWidget(sound_page)

        def pick(into, words, icon, options, now, turn):
            one = Pick(options, now)
            one.picked.connect(turn)
            one.setAccessibleName(words)
            line = row(words, icon, one)
            into.addWidget(line)
            return one, line

        self.shapes, _ = pick(lines, "Формат", "cut:crop", FRAME_LIST, self.shape, self.turn_shape)
        self.quality, self.quality_row = pick(lines, "Разрешение", "cut:zones", [(k, v) for k, v in QUALITIES], self.short, self.turn_quality)
        sizes = QWidget()
        pair = QHBoxLayout(sizes)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(8)
        self.wide, self.high = field(str(wide), 78), field(str(high), 78)
        times = Label("×", "", True)
        times.setFixedWidth(10)
        for one, words in ((self.wide, "Ширина"), (self.high, "Высота")):
            one.setAccessibleName(words)
            one.setValidator(QIntValidator(1, 99999, one))
            one.setAlignment(Qt.AlignCenter)
            one.textEdited.connect(self.typed)
        pair.addWidget(self.wide)
        pair.addWidget(times)
        pair.addWidget(self.high)
        pair.addStretch()
        lines.addWidget(row("Стороны, точек", "cut:fit", sizes))
        self.fps, _ = pick(lines, "Кадров в секунду", "clock", [(v, str(v)) for v in RATES], start["fps"], self.sum_up)
        self.back, _ = pick(lines, "Фон кадра", "cut:image", list(BACK_NAMES), start["back"], self.sum_up)
        self.sound, _ = pick(sounds, "Частота звука", "cut:music", [(48000, "48 кГц", "для видео"), (44100, "44,1 кГц", "как на диске")], start["rate"], self.sum_up)
        sounds.addWidget(Label("Дорожки и громкость настраиваются уже на ленте", "", True))
        lines.addStretch()
        sounds.addStretch()

        self.go = Flat("Создать" if fresh else "Применить", "cut:plus" if fresh else "cut:save", True, self.accept, 32)
        if not fresh:
            self.foot.addWidget(Label("Клипы останутся на местах", "", True), 1)
        else:
            self.foot.addStretch()
        self.foot.addWidget(Flat("Отмена", "x", False, self.leave, 32))
        self.foot.addWidget(self.go)
        self.sum_up()

    def turn_shape(self, shape):
        self.shape = shape
        self.resize_to()
        if shape == "own":
            self.wide.setFocus()
            self.wide.selectAll()

    def turn_quality(self, short):
        self.short = short
        self.resize_to()

    def resize_to(self):
        size = sides(self.shape, int(self.short)) if self.shape in RATIO else FORMATS["led"] if self.shape == "led" else None
        if size:
            self.wide.setText(str(size[0]))
            self.high.setText(str(size[1]))
        self.sum_up()

    def typed(self, _):
        """Человек сам набрал стороны: это уже свой размер."""
        if self.shape != "own":
            self.shape = "own"
            self.shapes.offer(self.shapes.options, "own")
        self.sum_up()

    def size_(self):
        """Стороны так, как они уйдут в проект: в пределах и чётные. None, если поле пустое."""
        try:
            return own_size(own_key(self.wide.text(), self.high.text()))
        except ValueError:
            return None

    def sum_up(self, *_):
        size = self.size_()
        self.quality_row.setVisible(self.shape in RATIO)          # 720p…4K есть только у готовых пропорций
        if size:
            self.frame.put(size, self.back.now)
        rate = "44,1" if self.sound.now == 44100 else "48"
        self.table.put([("Кадр", f"{size[0]}×{size[1]}" if size else f"от {SIDE_MIN} до {SIDE_MAX}"),
                        ("Кадры", f"{self.fps.now} в секунду"), ("Звук", f"{rate} кГц")])

    def result(self):
        size = self.size_()
        if not size:
            return None
        return {"name": self.name.text().strip(), "fmt": key_of(self.shape, *size), "fps": int(self.fps.now),
                "rate": int(self.sound.now), "back": self.back.now}

    def accept(self):
        made = self.result()
        if made:
            self.leave()
            self.done(made)


strict(Shape, Setup)
