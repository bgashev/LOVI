"""Окно добавления загрузки: список файлов с галочками, папка, место на диске."""
import math
import os
import shutil
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QLineEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import fileicons
from ..screenrec.tiles import pixmap_icon
from ..toolparts import painter
from ..widgets import T, button, label
from . import kind_of
from .archive import weight

BARE = 3      # «Добавить без списка»
DROP = 4      # «Убрать загрузку» у той, что ждала выбора
INDEX = Qt.UserRole
SIZE = Qt.UserRole + 1


def free_space(folder):
    """Сколько свободно там, куда будем качать (папки может ещё не быть)."""
    path = os.path.abspath(folder or ".")
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def file_icon(path, cache):
    kind = "music" if path.lower().endswith(fileicons.AUDIO) else \
        fileicons.kind_for(kind_of(path) or "")
    kind = kind if kind in fileicons.TYPES else ""
    if kind not in cache:
        if kind:
            image = QPixmap(40, 40)
            image.fill(Qt.transparent)
            p = painter(image)
            fileicons.paint(p, kind, "dark", 40)
            p.end()
        else:
            image = pixmap_icon("file", T["mu"], 40)
        cache[kind] = QIcon(image)
    return cache[kind]


class Waiting(QWidget):
    """Пока списка нет: бегущие пылинки и подпись."""

    def __init__(self):
        super().__init__()
        self.peers = 0
        self.setMinimumHeight(190)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)
        self.clock.start(30)

    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        centre = QPointF(self.width() / 2, self.height() / 2 - 24)
        p.setPen(Qt.NoPen)
        for i in range(36):
            angle = i / 36 * math.tau + now * (1.1 + i % 3 * .35)
            far = 34 + math.sin(now * 2 + i) * 9
            colour = QColor(("#ff5c39", "#17a673", "#2f8cff", "#7a5cff", "#f2a93b")[i % 5])
            p.setBrush(colour)
            size = 1.6 + (i % 4) * .6
            p.drawEllipse(centre + QPointF(math.cos(angle) * far * 1.5,
                                           math.sin(angle) * far * .8), size, size)
        p.setPen(QPen(QColor(T["fg"])))
        text = self.rect().adjusted(0, self.height() // 2 + 18, 0, 0)
        p.drawText(QRectF(text), Qt.AlignHCenter | Qt.AlignTop, "Получаю список файлов…")
        p.setPen(QColor(T["mu"]))
        note = f"участников на связи: {self.peers}" if self.peers else "ищу участников раздачи"
        p.drawText(QRectF(text.adjusted(0, 22, 0, 0)), Qt.AlignHCenter | Qt.AlignTop, note)


class AddDialog(QDialog):
    def __init__(self, parent, name, files, folder, peek=None, held=False):
        """files — [(путь, размер)]; пусто, пока их не пришлют: тогда peek() раз в полсекунды
        возвращает (имя, файлы, участники). held — загрузка уже в списке и ждёт выбора."""
        super().__init__(parent)
        self.setWindowTitle("Что скачать" if held else "Добавить загрузку")
        self.resize(560, 560)
        self.setStyleSheet(
            f"QDialog {{ background: {T['bg']}; }} QCheckBox, QTreeWidget {{ color: {T['fg']}; }} "
            f"QTreeWidget, QLineEdit {{ background: {T['card']}; color: {T['fg']}; "
            f"border: 1px solid {T['line']}; border-radius: 12px; padding: 4px; outline: none; }} "
            f"QTreeWidget::item {{ height: 28px; }} "
            f"QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}")
        self.peek, self.files = peek, []
        box = QVBoxLayout(self)
        box.setSpacing(8)
        self.title = label(name or "magnet-ссылка")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size: 15px; font-weight: 700;")
        box.addWidget(self.title)

        self.waiting = Waiting()
        box.addWidget(self.waiting, 1)
        self.listing = QWidget()
        inner = QVBoxLayout(self.listing)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(6)
        row = QHBoxLayout()
        self.summary = label("", "muted")
        row.addWidget(self.summary, 1)
        row.addWidget(button("Выбрать всё", "mini", lambda: self.check_all(True)))
        row.addWidget(button("Ничего", "mini", lambda: self.check_all(False)))
        inner.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(lambda *_: self.count())
        inner.addWidget(self.tree, 1)
        self.space = label("", "muted")
        inner.addWidget(self.space)
        box.addWidget(self.listing, 1)

        row = QHBoxLayout()
        self.folder = QLineEdit(folder)
        self.folder.setAccessibleName("Куда сохранить")
        self.folder.textChanged.connect(lambda _: self.count())
        row.addWidget(self.folder, 1)
        row.addWidget(button("Папка…", "soft", self.choose))
        box.addLayout(row)
        self.sequential = QCheckBox("Качать по порядку (можно смотреть, пока грузится)")
        self.start = QCheckBox("Начать сразу")
        self.start.setChecked(True)
        box.addWidget(self.sequential)
        box.addWidget(self.start)
        row = QHBoxLayout()
        self.bare = button("Добавить без списка", "soft", lambda: self.done(BARE))
        self.bare.setToolTip("Встанет в список и спросит про файлы, когда они придут")
        if held:
            row.addWidget(button("Убрать загрузку", "soft", lambda: self.done(DROP)))
        else:
            row.addWidget(self.bare)
        row.addStretch()
        row.addWidget(button("Позже" if held else "Отмена", "soft", self.reject))
        self.go = button("Скачать", "acc", self.accept)
        self.go.setDefault(True)
        row.addWidget(self.go)
        box.addLayout(row)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self.ask)
        if files:
            self.fill(files)
        else:
            self.listing.hide()
            self.go.setEnabled(False)
            if peek:
                self.clock.start(500)

    def ask(self):
        name, files, peers = self.peek()
        self.waiting.peers = peers
        if files:
            self.clock.stop()
            if name:
                self.title.setText(name)
            self.fill(files)

    def fill(self, files):
        self.files = files
        self.waiting.clock.stop()
        self.waiting.hide()
        self.bare.hide()
        self.listing.show()
        icons, folders = {}, {}
        paths = [path.replace("\\", "/") for path, _ in files]
        shown = [i for i, path in enumerate(paths) if "/.pad/" not in "/" + path]
        tops = {paths[i].split("/", 1)[0] for i in shown}
        # общая папка раздачи уже в заголовке — лишний уровень не нужен
        skip = 1 if len(tops) == 1 and all("/" in paths[i] for i in shown) else 0
        self.tree.blockSignals(True)
        for index in shown:
            *dirs, leaf = paths[index].split("/")[skip:]
            parent, trail = self.tree.invisibleRootItem(), ()
            for part in dirs:
                trail = (*trail, part)
                if trail not in folders:
                    node = QTreeWidgetItem(parent, [part, ""])
                    node.setFlags(node.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
                    node.setIcon(0, QIcon(pixmap_icon("folder", T["ac"], 40)))
                    folders[trail] = node
                parent = folders[trail]
            size = files[index][1]
            item = QTreeWidgetItem(parent, [leaf, weight(size)])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked)
            item.setData(0, INDEX, index)
            item.setData(0, SIZE, size)
            item.setIcon(0, file_icon(leaf, icons))
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
        self.tree.setRootIsDecorated(bool(folders))
        self.tree.expandAll()
        self.tree.blockSignals(False)
        self.go.setEnabled(True)
        self.count()

    def leaves(self, node=None):
        node = node or self.tree.invisibleRootItem()
        for i in range(node.childCount()):
            child = node.child(i)
            if child.data(0, INDEX) is None:
                yield from self.leaves(child)
            else:
                yield child

    def check_all(self, on):
        for item in list(self.leaves()):
            item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def count(self):
        if not self.files:
            return
        every = list(self.leaves())
        chosen = [i for i in every if i.checkState(0) == Qt.Checked]
        total = sum(i.data(0, SIZE) for i in chosen)
        self.summary.setText(f"Выбрано {len(chosen)} из {len(every)}  ·  {weight(total)}")
        free = free_space(self.folder.text().strip())
        short = free is not None and total > free
        self.space.setText("" if free is None else f"Свободно на диске: {weight(free)}"
                           + ("  —  не поместится!" if short else ""))
        self.space.setStyleSheet(f"color: {T['bad']}; font-weight: 700;" if short else "")
        self.go.setEnabled(bool(chosen))

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Куда сохранить", self.folder.text())
        if path:
            self.folder.setText(path)

    def priorities(self):
        """Приоритет каждого файла раздачи по порядку; None — списка ещё не было."""
        if not self.files:
            return None
        found = [0] * len(self.files)
        for item in self.leaves():
            if item.checkState(0) == Qt.Checked:
                found[item.data(0, INDEX)] = 4
        return found
