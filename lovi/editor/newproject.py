"""Окно проекта Cut: название, формат, разрешение, частота кадров, звук и фон.

Всё, что здесь выбирается, действительно доходит до предпросмотра и готового файла."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIntValidator, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ..toolparts import painter
from ..viewers import sheet
from ..voiceparts import Segments
from ..widgets import T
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


class Squared(Segments):
    """Переключатель с почти прямыми углами, как весь Cut."""

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(self.lens(), 6, 6)


class Form(QWidget):
    def __init__(self, start):
        super().__init__()
        self.shape, self.short = guess(start["fmt"])
        wide, high = FORMATS[start["fmt"]]
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 0)
        root.setSpacing(6)

        self.name = self.field(start["name"], "Название")
        self.name.setPlaceholderText("Без названия — возьму из первого файла")
        self.name.setMaxLength(80)
        self.add(root, "Название", self.name)

        self.shapes = self.pick(SHAPES, self.shape, 80, self.turn_shape, "Формат кадра")
        self.add(root, "Формат", self.shapes)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.quality = self.pick(QUALITIES, self.short, 62, self.turn_quality, "Разрешение")
        row.addWidget(self.quality)
        row.addStretch()
        self.wide, self.high = self.field(str(wide), "Ширина"), self.field(str(high), "Высота")
        times = QLabel("×")
        times.setStyleSheet(f"color: {T['mu']}; font-size: 16px;")
        for one in (self.wide, self.high):
            one.setValidator(QIntValidator(1, 99999, one))
            one.setAlignment(Qt.AlignCenter)
            one.setFixedWidth(92)
            one.textEdited.connect(self.typed)
        row.addWidget(self.wide)
        row.addWidget(times)
        row.addWidget(self.high)
        self.add(root, "Разрешение, пикселей", row)

        self.fps = self.pick([(str(v), str(v)) for v in RATES], str(start["fps"]), 96, self.sum_up, "Кадров в секунду")
        self.add(root, "Кадров в секунду", self.fps)

        row = QHBoxLayout()
        row.setSpacing(24)
        self.sound = self.pick([("44100", "44,1 кГц"), ("48000", "48 кГц")], str(start["rate"]), 90, self.sum_up, "Звук в готовом файле")
        self.back = self.pick(BACK_NAMES, start["back"], 82, self.sum_up, "Фон кадра")
        for words, control in (("Звук в файле", self.sound), ("Фон кадра", self.back)):
            column = QVBoxLayout()
            column.setSpacing(6)
            self.add(column, words, control)
            row.addLayout(column)
        row.addStretch()
        root.addLayout(row)

        self.note = QLabel()
        self.note.setStyleSheet(f"color: {T['mu']}; font-size: 12px; padding-top: 10px;")
        self.note.setAccessibleName("Итог")
        root.addWidget(self.note)
        self.dim()
        self.sum_up()

    def add(self, root, words, control):
        name = QLabel(words)
        name.setStyleSheet(f"color: {T['mu']}; font-size: 12px; font-weight: 600; padding-top: 8px;")
        root.addWidget(name)
        if isinstance(control, QHBoxLayout):
            root.addLayout(control)
        else:
            root.addWidget(control, 0, Qt.Alignment() if isinstance(control, QLineEdit) else Qt.AlignLeft)

    def field(self, value, words):
        one = QLineEdit(value)
        one.setAccessibleName(words)
        one.setStyleSheet(f"QLineEdit {{ font-size: 14px; font-weight: 600; min-height: 24px; padding: 6px 12px; background: {T['bg']}; color: {T['fg']}; "
                          f"border: 1px solid {T['line']}; border-radius: 8px; }} QLineEdit:focus {{ border-color: {T['mu']}; }}")
        return one

    def pick(self, options, current, cell, turn, words):
        one = Squared(list(options), current, cell, 36, True)
        one.setAccessibleName(words)
        one.changed.connect(lambda key: turn(key))
        return one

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
        if self.shape in RATIO:
            wide, high = sides(self.shape, int(self.short))
        elif self.shape == "led":
            wide, high = FORMATS["led"]
        else:
            wide = None
        if wide:
            self.wide.setText(str(wide))
            self.high.setText(str(high))
        self.dim()
        self.sum_up()

    def typed(self, _):
        """Человек сам набрал стороны: это уже свой размер."""
        if self.shape != "own":
            self.shape = "own"
            self.shapes.select("own")
        self.dim()
        self.sum_up()

    def dim(self):
        """720p…4K есть только у готовых пропорций."""
        live = self.shape in RATIO
        self.quality.setEnabled(live)
        veil = QGraphicsOpacityEffect(self.quality)
        veil.setOpacity(1.0 if live else .35)
        self.quality.setGraphicsEffect(veil)

    def size_(self):
        """Стороны так, как они уйдут в проект: в пределах и чётные. None, если поле пустое."""
        try:
            return own_size(own_key(self.wide.text(), self.high.text()))
        except ValueError:
            return None

    def sum_up(self, *_):
        size = self.size_()
        rate = "44,1" if self.sound.key() == "44100" else "48"
        self.note.setText(f"{size[0]}×{size[1]} · {self.fps.key()} кадров в секунду · звук {rate} кГц · MP4" if size
                          else f"Стороны от {SIDE_MIN} до {SIDE_MAX} пикселей")

    def result(self):
        size = self.size_()
        if not size:
            return None
        return {"name": self.name.text().strip(), "fmt": key_of(self.shape, *size), "fps": int(self.fps.key()),
                "rate": int(self.sound.key()), "back": self.back.key()}


def ask(parent, start, fresh=True):
    """Окно нового ролика или его параметров. → {"name", "fmt", "fps", "rate", "back"} или None."""
    box = sheet.Sheet(parent.window(), "Новый ролик" if fresh else "Параметры ролика", 528, note="" if fresh else "Клипы останутся на местах", art="new")
    form = Form(start)
    box.body.addWidget(form)
    go = sheet.pill("Создать" if fresh else "Применить", box.accept, "go")
    go.setDefault(True)
    box.foot(sheet.pill("Отмена", box.reject), go)
    QTimer.singleShot(0, go.setFocus)
    if not box.exec():
        return None
    return form.result()
