"""LOVI Архив: заглянуть внутрь, распаковать, проверить и запаковать."""
import math
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDrag, QKeySequence, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QStackedWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..converter import natural
from ..editor.controls import IconButton
from ..parts import font
from ..screenrec.tiles import Tile, icon as draw, pixmap_icon
from ..toolparts import painter
from ..widgets import T, Segmented, button, label
from . import KINDS, arc, kind_of, open_viewer
from .base import ViewerWindow


def weight(size):
    if size < 1024:
        return f"{size} Б"
    for unit in ("КБ", "МБ", "ГБ", "ТБ"):
        size /= 1024
        if size < 1024 or unit == "ТБ":
            return f"{size:.0f} {unit}" if size >= 100 else f"{size:.1f} {unit}".replace(".", ",")


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def children(found, folder):
    """Что лежит в папке архива: [(имя, это папка, запись или None, размер, упаковано)]."""
    inside, prefix = {}, folder + "/" if folder else ""
    for entry in found:
        name = entry.name.replace("\\", "/").rstrip("/")
        if not name.startswith(prefix) or name == folder:
            continue
        head, deeper, _ = name[len(prefix):].partition("/")
        if not head:
            continue
        item = inside.setdefault(head, [head, False, None, 0, 0])
        if deeper or entry.folder:
            item[1] = True
        else:
            item[2] = entry
        item[3] += entry.size
        item[4] += entry.packed or 0
    return sorted(inside.values(), key=lambda i: (not i[1], natural(i[0])))


DRAG_LIMIT = 1024 ** 3  # больше гигабайта тащить мышью долго: окно бы «зависло»


class Contents(QTreeWidget):
    """Список архива: выбранное можно вытащить мышью на рабочий стол и в папки."""

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)

    def startDrag(self, _):
        paths = self.viewer.pull_chosen()
        if not paths:
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(pixmap_icon("file", T["ac"]).pixmap(32, 32))
        drag.exec(Qt.CopyAction)


class Tank(QWidget):
    """Пока идёт работа: коробка наполняется волной."""
    stop = Signal()

    def __init__(self):
        super().__init__()
        self.share, self.shown, self.phase = 0.0, 0.0, 0.0
        self.title = ""
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.cancel = button("Остановить", "soft", self.stop.emit)
        self.cancel.setParent(self)
        self.cancel.setFixedSize(130, 34)

    def begin(self, title):
        self.title, self.share, self.shown = title, 0.0, 0.0
        self.timer.start()

    def tick(self):
        self.phase += .06
        self.shown += (self.share - self.shown) * .075
        self.update()

    def resizeEvent(self, _):
        self.cancel.move((self.width() - 130) // 2, self.height() // 2 + 118)

    def paintEvent(self, _):
        p = painter(self)
        side = 160.0
        box = QRectF(self.width() / 2 - side / 2, self.height() / 2 - 120, side, side)
        shape = QPainterPath()
        shape.addRoundedRect(box, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawPath(shape)
        level = box.bottom() - side * self.shown
        wave = QPainterPath()
        wave.moveTo(box.left(), box.bottom())
        high = 6 * (1 - abs(self.shown - .5) * 1.6)
        for step in range(0, 41):
            x = box.left() + side * step / 40
            wave.lineTo(x, level + math.sin(self.phase + step / 6.3) * max(1.0, high))
        wave.lineTo(box.right(), box.bottom())
        wave.closeSubpath()
        p.setBrush(QColor(T["ac"]))
        p.drawPath(wave.intersected(shape))
        p.setPen(QColor(T["on" if self.shown > .55 else "fg"]))
        p.setFont(font(30))
        p.drawText(box, Qt.AlignCenter, f"{round(self.shown * 100)}%")
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QRectF(0, box.bottom() + 20, self.width(), 24), Qt.AlignCenter, self.title)


class Hollow(QWidget):
    """Пустой новый архив: куда бросить и чем добавить."""

    def __init__(self, parent, files, folder):
        super().__init__(parent)
        self.buttons = (Tile("act", "Файлы", files, "file"), Tile("act", "Папка", folder, "folder"))
        for item in self.buttons:
            item.setParent(self)
            item.setFixedSize(132, 42)

    def resizeEvent(self, _):
        for i, item in enumerate(self.buttons):
            item.move(self.width() // 2 - 138 + i * 144, self.height() // 2 + 66)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(14, 14, -14, -14)
        p.setPen(QPen(QColor(T["line"]), 1.6, Qt.DashLine))
        p.drawRoundedRect(box, 20, 20)
        spot = QPointF(self.width() / 2, self.height() / 2 - 62)
        p.setPen(Qt.NoPen)
        for radius, alpha in ((58, 16), (44, 30)):
            halo = QColor(T["ac"])
            halo.setAlpha(alpha)
            p.setBrush(halo)
            p.drawEllipse(spot, radius, radius)
        draw(p, "box", spot, T["ac"], 44)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(16))
        p.drawText(QRectF(0, spot.y() + 66, self.width(), 26), Qt.AlignCenter,
                   "Брось сюда файлы и папки")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(0, spot.y() + 92, self.width(), 20), Qt.AlignCenter,
                   "Запакую. Или открой готовый архив: Ctrl+O")


class Packed(QWidget):
    """Полоса «сколько занимает → сколько внутри»."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(46)
        self.text, self.share = "", None

    def set(self, text, share):
        self.text, self.share = text, share
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(18, 2, self.width() - 36, 22), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        wide = self.width() - 36
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(18, 30, wide, 6), 3, 3)
        if self.share is not None:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(18, 30, max(6, wide * min(1.0, self.share)), 6), 3, 3)


class Viewer(ViewerWindow):
    kind = "archive"
    listed = Signal(str, object, object)
    moved = Signal(float)
    finished = Signal(object, object)
    least = (720, 520)
    usual = (900, 640)

    def __init__(self, host=None):
        super().__init__(host)
        self.found, self.folder, self.password = [], "", ""
        self.stopper, self.thread, self.after = None, None, None
        self.back_to = ""
        self.sources, self.last_move, self.auto = [], 0.0, False
        self.queue = []  # ждут «Распаковать здесь»
        self.pulled = []  # временные папки с тем, что вытаскивали мышью
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.root.addWidget(self.stack, 1)
        self.browse_page, self.create_page, self.tank = QWidget(), QWidget(), Tank()
        for page in (self.browse_page, self.create_page, self.tank):
            self.stack.addWidget(page)
        self.build_browse()
        self.build_create()
        self.tank.stop.connect(self.cancel)
        self.action("add", "Новый архив", "Ctrl+N", self.new_archive)
        self.listed.connect(self.show_list)
        self.moved.connect(self.progressed)
        self.finished.connect(self.done)
        for keys, slot in (("Ctrl+N", self.new_archive), ("Ctrl+E", self.extract_all),
                           ("Ctrl+F", self.search.setFocus), ("Backspace", self.up)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.new_archive()
        self.fill_pile()
        self.retheme()

    def retheme(self):
        field = (f"QLineEdit {{ background: {T['card']}; color: {T['fg']}; border: 1px solid "
                 f"{T['line']}; border-radius: 15px; padding: 5px 12px; }}"
                 f"QLineEdit:focus {{ border-color: {T['ac']}; }}")
        for item in (self.search, self.out_name, self.out_password):
            item.setStyleSheet(field)
        plate = (f"background: {T['card']}; color: {T['fg']}; border: none; border-radius: 16px; "
                 f"outline: none;")
        self.tree.setStyleSheet(
            f"QTreeWidget {{ {plate} padding: 4px; }}"
            f"QTreeWidget::item {{ height: 30px; }}"
            f"QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}"
            f"QHeaderView::section {{ background: {T['card']}; color: {T['mu']}; border: none; "
            f"padding: 6px; }}")
        self.pile.setStyleSheet(f"QListWidget {{ {plate} padding: 8px; }}"
                                f"QListWidget::item {{ height: 28px; }}"
                                f"QListWidget::item:selected {{ background: {T['soft']}; "
                                f"color: {T['fg']}; }}")

    def pill(self, text, slot, style="soft"):
        item = button(text, style, slot)
        item.setStyleSheet("min-height: 34px; max-height: 34px; border-radius: 17px; "
                           "padding: 0 16px;")
        item.setFocusPolicy(Qt.NoFocus)
        return item

    def build_browse(self):
        box = QVBoxLayout(self.browse_page)
        box.setContentsMargins(14, 0, 14, 14)
        box.setSpacing(8)
        self.summary = Packed()
        box.addWidget(self.summary)
        row = QHBoxLayout()
        self.back_button = IconButton("prev", "Назад", "Backspace", self.up)
        row.addWidget(self.back_button)
        self.crumbs = label("", "muted")
        row.addWidget(self.crumbs, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти файл")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(200)
        self.search.textChanged.connect(self.fill)
        row.addWidget(self.search)
        box.addLayout(row)
        self.tree = Contents(self)
        self.tree.setHeaderLabels(["Имя", "Размер", "Сжато", "Изменён"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, wide in ((1, 90), (2, 90), (3, 130)):
            header.resizeSection(column, wide)
        self.tree.itemActivated.connect(self.activate)
        self.tree.setAccessibleName("Содержимое архива")
        box.addWidget(self.tree, 1)
        row = QHBoxLayout()
        row.addWidget(self.pill("Распаковать всё", self.extract_all, "acc"))
        row.addWidget(self.pill("Выбранное", self.extract_chosen))
        row.addWidget(self.pill("В папку…", self.extract_to))
        row.addStretch()
        row.addWidget(self.pill("Проверить", self.check))
        box.addLayout(row)

    def build_create(self):
        box = QVBoxLayout(self.create_page)
        box.setContentsMargins(14, 4, 14, 14)
        box.setSpacing(10)
        self.hint_line = label("Брось сюда файлы и папки — запакую. Или открой архив (Ctrl+O).",
                               "muted")
        self.hint_line.setAlignment(Qt.AlignCenter)
        box.addWidget(self.hint_line)
        self.hint_line.hide()
        self.pile = QListWidget()
        self.pile.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.pile.setAccessibleName("Что запаковать")
        box.addWidget(self.pile, 1)
        self.hollow = Hollow(self.pile, self.add_files, self.add_folder)
        self.pile.installEventFilter(self)
        row = QHBoxLayout()
        self.pile_buttons = [Tile("act", name, slot, mark) for name, slot, mark in (
            ("Файлы", self.add_files, "file"), ("Папка", self.add_folder, "folder"),
            ("Убрать", self.drop_chosen, "trash"))]
        for item in self.pile_buttons:
            item.setFixedSize(118, 38)
            item.setFocusPolicy(Qt.NoFocus)
            row.addWidget(item)
        row.addStretch()
        self.total = label("", "muted")
        row.addWidget(self.total)
        box.addLayout(row)
        row = QHBoxLayout()
        self.out_name = QLineEdit()
        self.out_name.setPlaceholderText("Имя архива")
        row.addWidget(self.out_name, 1)
        self.out_password = QLineEdit()
        self.out_password.setPlaceholderText("Пароль (не обязательно)")
        self.out_password.setEchoMode(QLineEdit.Password)
        row.addWidget(self.out_password, 1)
        box.addLayout(row)
        row = QHBoxLayout()
        self.format = Segmented([("zip", "ZIP"), ("7z", "7z"), ("targz", "TAR.GZ")], "zip",
                                width=66, track=True)
        self.level = Segmented([("1", "Быстро"), ("5", "Обычно"), ("9", "Сильно")], "5",
                               width=74, track=True)
        row.addWidget(self.format)
        row.addWidget(self.level)
        row.addStretch()
        row.addWidget(self.pill("Создать архив", self.make, "acc"))
        box.addLayout(row)

    def eventFilter(self, source, event):
        if source is self.pile and event.type() == QEvent.Resize:
            self.hollow.resize(self.pile.size())
        return super().eventFilter(source, event)

    def unpack_now(self, path):
        """«Распаковать здесь»: несколько архивов — по очереди."""
        if self.busy() or self.auto:
            self.queue.append(path)
            return
        self.auto = True
        self.load(path)

    def next_queued(self):
        if self.queue and not self.busy() and not self.auto:
            self.unpack_now(self.queue.pop(0))

    # --- открыть архив ------------------------------------------------------------
    def load(self, path, password=""):
        if self.busy():
            return self.say("Дождись, пока закончу")
        self.opened(path)
        self.stack.setCurrentWidget(self.browse_page)
        self.found, self.folder, self.password = [], "", password
        self.back_to = ""  # папка, в которой остаться после перечитывания
        self.tree.clear()
        self.summary.set("Читаю архив…", None)

        def work():
            try:
                result, error = arc.entries(path, password), None
            except arc.ArcError as problem:
                result, error = None, problem
            except OSError:
                result, error = None, arc.ArcError("файл не читается")
            try:
                self.listed.emit(path, result, error)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def ask_password(self, why):
        text, ok = QInputDialog.getText(self, "Архив под паролем", why.capitalize() + ":",
                                        QLineEdit.Password)
        return text if ok and text else None

    def show_list(self, path, found, error):
        if path != self.path:
            return
        if error:
            if isinstance(error, arc.NeedPassword):
                password = self.ask_password(str(error))
                if password:
                    return self.load(path, password)
            self.auto = False
            return self.summary.set(str(error).capitalize(), None)
        self.found = found
        self.folder, self.back_to = self.back_to, ""
        files = [e for e in found if not e.folder]
        inside = sum(e.size for e in files)
        outside = os.path.getsize(path)
        text = f"{len(files)} {plural(len(files), 'файл', 'файла', 'файлов')}"
        if inside:
            text += f" · внутри {weight(inside)} · архив {weight(outside)}"
            if outside < inside:
                text += f" · −{round((1 - outside / inside) * 100)}%"
        if any(e.locked for e in files):
            text += " · под паролем"
        self.summary.set(text, outside / inside if inside else None)
        self.fill()
        if self.auto:  # «Распаковать здесь» из меню Проводника
            self.auto = False
            self.extract_all()

    def fill(self):
        self.tree.clear()
        query = self.search.text().strip().casefold()
        if query:
            rows = [[e.name, False, e, e.size, e.packed or 0] for e in self.found
                    if not e.folder and query in e.name.casefold()][:2000]
        else:
            rows = children(self.found, self.folder)
        for name, is_folder, entry, size, packed in rows:
            item = QTreeWidgetItem([name,
                                    weight(size) if size or not is_folder else "",
                                    weight(packed) if packed else "",
                                    entry.when if entry else ""])
            full = name if query else f"{self.folder}/{name}" if self.folder else name
            item.setData(0, Qt.UserRole, (full, is_folder))
            item.setIcon(0, pixmap_icon("folder" if is_folder else "file",
                                        T["ac"] if is_folder else T["mu"]))
            for column in (1, 2):
                item.setTextAlignment(column, Qt.AlignRight | Qt.AlignVCenter)
            self.tree.addTopLevelItem(item)
        self.crumbs.setText("Найдено: " + str(len(rows)) if query else
                            "/ " + self.folder.replace("/", "  /  ") if self.folder else "/")
        self.back_button.setEnabled(bool(self.folder))

    def up(self):
        if self.stack.currentWidget() is self.browse_page and self.folder:
            self.folder = self.folder.rpartition("/")[0]
            self.fill()

    def activate(self, item, _=0):
        name, is_folder = item.data(0, Qt.UserRole)
        if is_folder:
            self.folder = name
            return self.fill()
        # открыть один файл: во временную папку, а оттуда в свой просмотрщик
        where = tempfile.mkdtemp(prefix="lovi-peek-")

        def show(result):
            what = kind_of(result)
            if what:
                open_viewer(self.host, what, result)
            elif self.host is not None:  # незнакомое (и программы) не запускаем сами
                self.host.reveal_path(Path(result))

        self.run("Достаю файл", lambda p, c: arc.extract(
            self.path, where, [self.raw_name(name)], self.password, p, c), show)

    def raw_name(self, shown):
        return next((e.name for e in self.found
                     if e.name.replace("\\", "/").rstrip("/") == shown), shown)

    def chosen(self):
        return [self.raw_name(i.data(0, Qt.UserRole)[0]) for i in self.tree.selectedItems()]

    def pull_chosen(self):
        """Достать выделенное во временную папку перед перетаскиванием."""
        names = self.chosen()
        if not names or not self.path or self.busy():
            return []
        picked = arc._chosen(self.found, names)
        if any(e.locked for e in picked) and not self.password:
            self.password = self.ask_password("нужен пароль") or ""
            if self.password:
                self.say("Пароль принят: перетащи ещё раз")
            return []
        if sum(e.size for e in picked) > DRAG_LIMIT:
            self.say("Это больше 1 ГБ: распакуй кнопкой «В папку…»")
            return []
        where = tempfile.mkdtemp(prefix="lovi-drag-")
        self.pulled.append(where)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return arc.pull(self.path, names, where, self.password)
        except arc.ArcError as problem:
            if isinstance(problem, arc.NeedPassword):
                self.password = ""
            self.say(str(problem).capitalize())
        except OSError:
            self.say("Не получилось достать из архива")
        finally:
            QApplication.restoreOverrideCursor()
        return []

    # --- добавление в открытый архив -------------------------------------------
    def add_inside(self, paths):
        if self.busy():
            return self.say("Дождись, пока закончу")
        if any(e.locked for e in self.found) and not self.password:
            self.password = self.ask_password("нужен пароль") or ""
            if not self.password:
                return
        path, folder, password = self.path, self.folder, self.password

        def show(result):
            self.load(result, password)
            self.back_to = folder
            self.say("Добавил в архив")

        self.run("Добавляю в архив", lambda p, c: arc.append(
            path, paths, folder, password, p, c), show)

    # --- распаковка ------------------------------------------------------------
    def extract(self, destination, names=None):
        if not self.found:
            return
        if any(e.locked for e in self.found) and not self.password:
            self.password = self.ask_password("нужен пароль") or ""
            if not self.password:
                return
        path = self.path

        def show(result):
            self.say(f"Готово: {os.path.basename(result)}")
            if self.host is not None:
                self.host.reveal_path(Path(result))

        self.run("Распаковываю", lambda p, c: arc.extract(
            path, destination, names, self.password, p, c), show)

    def extract_all(self):
        if self.path:
            self.extract(os.path.dirname(self.path))

    def extract_chosen(self):
        names = self.chosen()
        if not names:
            return self.say("Сначала выдели, что достать")
        self.extract(os.path.dirname(self.path), names)

    def extract_to(self):
        if not self.path:
            return
        folder = QFileDialog.getExistingDirectory(self, "Куда распаковать",
                                                  os.path.dirname(self.path))
        if folder:
            self.extract(folder, self.chosen() or None)

    def check(self):
        if not self.found:
            return
        if any(e.locked for e in self.found) and not self.password:
            self.password = self.ask_password("нужен пароль") or ""
            if not self.password:
                return
        path = self.path
        self.run("Проверяю", lambda p, c: arc.test(path, self.password, p, c),
                 lambda _: self.say("Архив цел"))

    # --- создание ------------------------------------------------------------
    def new_archive(self):
        if self.busy():
            return
        self.path = None
        self.name.setText("Новый архив")
        self.setWindowTitle("LOVI Архив")
        self.stack.setCurrentWidget(self.create_page)

    def pack(self, paths):
        """Добавить файлы и папки в будущий архив."""
        if self.stack.currentWidget() is not self.create_page:
            self.new_archive()
        for path in paths:
            path = os.path.abspath(path)
            if os.path.exists(path) and path not in self.sources:
                self.sources.append(path)
        self.fill_pile()

    def fill_pile(self):
        self.pile.clear()
        for path in self.sources:
            folder = os.path.isdir(path)
            self.pile.addItem(QListWidgetItem(
                pixmap_icon("folder" if folder else "file", T["ac"] if folder else T["mu"]),
                os.path.basename(path)))
        self.hollow.setVisible(not self.sources)
        for item in self.pile_buttons:
            item.setVisible(bool(self.sources))
        count = len(self.sources)
        self.total.setText(f"{count} {plural(count, 'пункт', 'пункта', 'пунктов')}" if count else "")
        if count and not self.out_name.text():
            first = self.sources[0]
            self.out_name.setText(os.path.basename(first) if os.path.isdir(first)
                                  else os.path.splitext(os.path.basename(first))[0])

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Какие файлы")
        if paths:
            self.pack(paths)

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Какую папку")
        if path:
            self.pack([path])

    def drop_chosen(self):
        gone = {self.pile.row(i) for i in self.pile.selectedItems()}
        self.sources = [p for n, p in enumerate(self.sources) if n not in gone]
        if not self.sources:
            self.out_name.clear()
        self.fill_pile()

    def make(self):
        if not self.sources:
            return self.say("Сначала добавь файлы или папку")
        fmt = self.format.key()
        password = self.out_password.text()
        if password and fmt == "targz":
            return self.say("TAR.GZ не умеет пароль: выбери ZIP или 7z")
        name = (arc.safe(self.out_name.text().strip()) or "архив").replace("/", "_")
        if not name.lower().endswith(arc.FORMATS[fmt]):
            name += arc.FORMATS[fmt]
        target = os.path.join(os.path.dirname(self.sources[0]), name)
        level = int(self.level.key())
        sources = list(self.sources)

        def show(result):
            self.sources = []
            self.out_name.clear()
            self.out_password.clear()
            self.fill_pile()
            self.load(result, password)

        self.run("Упаковываю", lambda p, c: arc.create(sources, target, fmt, level, password, p, c),
                 show)

    # --- работа в фоне --------------------------------------------------------
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def run(self, title, job, after):
        if self.busy():
            return
        self.before = self.stack.currentWidget()
        self.after, self.stopper = after, threading.Event()
        self.tank.begin(title)
        self.stack.setCurrentWidget(self.tank)
        stopper = self.stopper

        def report(share):
            if share >= 1 or time.monotonic() - self.last_move > .05:
                self.last_move = time.monotonic()
                self.moved.emit(share)

        def work():
            try:
                result, error = job(report, stopper), None
            except arc.ArcError as problem:
                result, error = None, problem
            except OSError as problem:
                result, error = None, arc.ArcError(problem.strerror or str(problem))
            except Exception:
                result, error = None, arc.ArcError("не получилось")
            try:
                self.finished.emit(result, error)
            except RuntimeError:
                pass

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def progressed(self, share):
        self.tank.share = share

    def done(self, result, error):
        self.thread.join(2)
        self.thread = None
        self.tank.timer.stop()
        self.stack.setCurrentWidget(self.before)
        if isinstance(error, arc.NeedPassword):
            self.password = ""
        if error:
            self.say(str(error).capitalize())
        else:
            self.after(result)
        QTimer.singleShot(0, self.next_queued)

    def cancel(self):
        if self.stopper:
            self.stopper.set()

    # --- окно ----------------------------------------------------------------
    def browse(self):
        kinds = " ".join("*" + e for e in KINDS["archive"])
        path, _ = QFileDialog.getOpenFileName(self, "Открыть архив", os.path.expanduser("~"),
                                              f"Архивы ({kinds})")
        if path:
            self.load(path)

    def dropEvent(self, event):
        if event.source() is self.tree:  # своё же, вернули обратно
            return event.ignore()
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and self.path and self.stack.currentWidget() is self.browse_page:
            event.acceptProposedAction()
            return self.add_inside(paths)
        creating = self.stack.currentWidget() is self.create_page
        if len(paths) == 1 and os.path.isfile(paths[0]) and kind_of(paths[0]) == "archive" \
                and not (creating and self.sources):
            self.load(paths[0])
        elif paths:
            self.pack(paths)
        event.acceptProposedAction()

    def lovi_entries(self):
        return [("Распаковать всё", self.extract_all), ("Новый архив", self.new_archive)]

    def closeEvent(self, event):
        if self.busy():
            self.cancel()
            self.thread.join(5)
        for where in self.pulled:
            shutil.rmtree(where, ignore_errors=True)
        self.pulled = []
        super().closeEvent(event)
