"""«LOVI Память» в плашке результата, по эталону «Линза», вариант «Кольцо»: кольцо видов файлов
с итогом в середине, легенда со значками, сколько свободно на диске, тяжёлые папки и файлы
с мини-полосками и поиск одинаковых файлов. Действия лежат на одной капсуле."""
import math
import os

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..disk import scan as disk
from ..widgets import T
from . import lens, resultparts
from .cards import kit

INNER = kit.WIDE - 32
KEYS = {name: key for key, name in disk.NAMES.items()}


def count(n, one, few, many):
    tail = n % 100
    word = many if 11 <= tail <= 14 else one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many
    return f"{n:,}".replace(",", " ") + " " + word


def kind_icon(p, key, box):
    """Квадратик цвета вида файлов с белым значком."""
    from ..cutoutparts import icon
    from ..disk.parts import KIND_GLYPH   # подключает значки видов файлов
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(disk.COLORS.get(key, disk.COLORS["other"])))
    p.drawRoundedRect(box, box.width() * .32, box.width() * .32)
    inset = box.width() * .22
    icon(p, KIND_GLYPH.get(key, "d_more"), box.adjusted(inset, inset, -inset, -inset), "#FFFFFF", 2.1)


def folder_icon(p, box):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["soft"]))
    p.drawRoundedRect(box, box.width() * .32, box.width() * .32)
    lens.draw(p, "folder", box.center(), box.width() * .62, T["ac"], 1.7)


def reveal(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


class Well(QWidget):
    """Светлый «колодец» внутри плашки."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)


class Ring(QWidget):
    """Кольцо «из чего состоит» и легенда: значок вида, название, размер."""

    SIDE, STROKE, ROW = 112, 12, 24

    def __init__(self, data):
        super().__init__()
        self.data = data
        self.kinds = data.get("kinds", [])
        self.setFixedSize(INNER, max(self.SIDE + 8, len(self.kinds) * self.ROW + 4))
        self.setToolTip(data.get("path", ""))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = (self.height() - self.SIDE) / 2
        half = self.STROKE / 2
        circle = QRectF(half + 2, top + half, self.SIDE - self.STROKE, self.SIDE - self.STROKE)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(kit.inner() if not kit.dark() else QColor(T["soft"]), self.STROKE))
        p.drawEllipse(circle)
        total = sum(k[2] for k in self.kinds) or 1
        gap = 3 / (math.pi * circle.width()) * 360   # 3 пикселя между кусками
        at = 90.0
        for _, color, size, _ in self.kinds:
            span = 360 * size / total
            if span > gap + .5:
                p.setPen(QPen(QColor(color), self.STROKE, Qt.SolidLine, Qt.FlatCap))
                p.drawArc(circle, int((at - gap / 2) * 16), int(-(span - gap) * 16))
            at -= span
        centre = circle.center()
        p.setPen(QColor(T["fg"]))
        p.setFont(lens.font(14, True))
        p.drawText(QRectF(centre.x() - 44, centre.y() - 17, 88, 20), Qt.AlignCenter,
                   disk.human(self.data.get("size", 0)))
        p.setPen(QColor(T["mu"]))
        p.setFont(lens.font(10, False))
        p.drawText(QRectF(centre.x() - 44, centre.y() + 3, 88, 16), Qt.AlignCenter,
                   count(self.data.get("files", 0), "файл", "файла", "файлов"))
        left = self.SIDE + 22
        y = (self.height() - len(self.kinds) * self.ROW) / 2
        for name, _, size, _ in self.kinds:
            kind_icon(p, KEYS.get(name, "other"), QRectF(left, y + 1, 22, 22))
            p.setFont(lens.font(12, False))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(left + 30, y, self.width() - left - 110, self.ROW),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, int(self.width() - left - 110)))
            p.setFont(lens.font(12, True))
            p.drawText(QRectF(self.width() - 78, y, 76, self.ROW), Qt.AlignVCenter | Qt.AlignRight,
                       disk.human(size))
            y += self.ROW


class Free(Well):
    """Сколько занято и свободно на диске, где лежит папка."""

    def __init__(self, drive):
        super().__init__()
        self.name, self.total, self.free = drive
        self.setFixedHeight(54)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        used = max(0, self.total - self.free)
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(14, 8, self.width() - 28, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{self.name} занято {disk.human(used)} из {disk.human(self.total)}")
        p.setFont(lens.font(12, True))
        p.drawText(QRectF(14, 8, self.width() - 28, 18), Qt.AlignVCenter | Qt.AlignRight,
                   f"свободно {disk.human(self.free)}")
        track = QRectF(14, 34, self.width() - 28, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 3, 3)
        share = used / self.total if self.total else 0
        if share > 0:
            part = QRectF(track.left(), track.top(), max(6.0, track.width() * share), 6)
            shade = QLinearGradient(part.topLeft(), part.topRight())
            soft = QColor(T["ac"])
            soft.setAlphaF(.55)
            shade.setColorAt(0, soft)
            shade.setColorAt(1, QColor(T["ac"]))
            p.setBrush(shade)
            p.drawRoundedRect(part, 3, 3)


class Mini(QWidget):
    """Мини-полоска: доля от самого тяжёлого в списке."""

    def __init__(self, share):
        super().__init__()
        self.share = share
        self.setFixedSize(52, 6)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(0, 0, max(6.0, self.width() * self.share), 6), 3, 3)


class Mark(QWidget):
    """Значок строки: папка или квадратик вида файла."""

    def __init__(self, path):
        super().__init__()
        self.key = None if os.path.isdir(path) else disk.kind_of(path)
        self.setFixedSize(24, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        folder_icon(p, box) if self.key is None else kind_icon(p, self.key, box)


def heavy(title, items):
    """Список «тяжёлых» в колодце: значок, имя, мини-полоска, размер, кнопка папки."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    lay.addWidget(kit.Elide(title, 11, True, muted=True))
    well = Well()
    rows = QVBoxLayout(well)
    rows.setContentsMargins(10, 6, 6, 6)
    rows.setSpacing(2)
    most = max(size for _, size in items) or 1
    for path, size in items:
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(Mark(path))
        name = kit.Elide(os.path.basename(path.rstrip("/\\")) or path, 12)
        name.setToolTip(path)
        row.addWidget(name, 1)
        row.addWidget(Mini(size / most), 0, Qt.AlignVCenter)
        weight = kit.Elide(disk.human(size), 12, True)
        weight.setFixedWidth(64)
        row.addWidget(weight)
        row.addWidget(kit.Glyph("folder", "Показать в папке", lambda p=path: reveal(p), 26))
        rows.addLayout(row)
    lay.addWidget(well)
    return box


def disk_card(data, open_tool=None):
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    name = os.path.basename(data["path"].rstrip("/\\")) or data["path"]
    head = kit.Elide(name, 13, True)
    head.setToolTip(data["path"])
    lay.addWidget(head)
    if data.get("kinds"):
        lay.addWidget(Ring(data))
    if data.get("drive"):
        lay.addWidget(Free(data["drive"]))
    for title, key in (("Тяжёлые папки", "folders"), ("Тяжёлые файлы", "big")):
        if data.get(key):
            lay.addWidget(heavy(title, data[key]))
    slot = QVBoxLayout()   # сюда ляжет список одинаковых файлов
    slot.setSpacing(0)
    lay.addLayout(slot)
    if "dupes" in data:
        slot.addWidget(resultparts.Dupes(data["dupes"]))
    if data.get("denied"):
        lay.addWidget(kit.Elide(f"Не пустили в {data['denied']} мест: цифры могут быть чуть меньше",
                                11, muted=True))
    group = kit.Group()
    if "dupes" not in data and os.path.isdir(data.get("path", "")):
        group.add(resultparts.FindDupes(data["path"], lambda g: data.__setitem__("dupes", g),
                                        slot.addWidget))
    if open_tool:
        group.add(lens.Capsule("Открыть LOVI Память", lambda *_: open_tool(data["path"]), "ink", "open"))
    if group.layout().count():
        lay.addWidget(group, 0, Qt.AlignLeft)
    return box
